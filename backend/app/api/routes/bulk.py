# backend/app/api/routes/bulk.py
"""
Bulk student upload — extended with automatic company + internship creation
and internship type (onsite/online) handling.

POST /api/v2/students/bulk
    - CSV columns (header names case-insensitive, whitespace stripped):
        student_id, name, email                           (required)
        company_name, geofence_center_lat, geofence_center_lng,
        geofence_radius,
        internship_name, internship_type,
        internship_start_date, internship_end_date,
        daily_start_time, daily_end_time, is_paid, stipend_amount  (optional)
    - Dedup:
        company → name (ilike)
        internship → (company, name) ilike
        student → student_id OR email
        assignment → (student, internship)
    - internship_type defaults to "onsite" if not provided
    - For onsite → geofence lat/lng/radius required if creating the company
    - For online → geofence fields can be blank
    - Per-row atomicity via savepoints
    - All new students get "password123"
"""
from __future__ import annotations

import csv
import io
import logging
import re
import secrets
from datetime import date, datetime, time
from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession

from ...models import Student, Company, Internship, InternshipAssignment
from ...core.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v2/students", tags=["v2-bulk"])

DEFAULT_PASSWORD = "password123"
REQUIRED_COLUMNS = {"student_id", "name", "email"}
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MAX_ROWS = 500
VALID_TYPES = {"onsite", "online"}


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class BulkRowResult(BaseModel):
    row: int
    status: str                 # "created" | "skipped" | "error"
    student_id: Optional[str] = None
    student_pk: Optional[int] = None
    company_id: Optional[int] = None
    internship_id: Optional[int] = None
    assignment_id: Optional[int] = None
    reason: Optional[str] = None


class BulkUploadResponse(BaseModel):
    total: int
    created: int
    skipped: int
    errors: int
    companies_created: int = 0
    internships_created: int = 0
    results: list[BulkRowResult]


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _norm(s: Optional[str]) -> str:
    return (s or "").strip()


def _parse_bool(s: Optional[str]) -> bool:
    return _norm(s).lower() in ("1", "true", "yes", "y", "paid")


def _parse_date(s: Optional[str]) -> Optional[date]:
    s = _norm(s)
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_time(s: Optional[str], default: Optional[time] = None) -> Optional[time]:
    s = _norm(s)
    if not s:
        return default
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    return default


def _parse_float(s: Optional[str]) -> Optional[float]:
    s = _norm(s)
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Get-or-create helpers
# ---------------------------------------------------------------------------

def _get_or_create_company(
    db: DBSession, row: dict, internship_type: str
) -> tuple[Optional[Company], bool, Optional[str]]:
    name = _norm(row.get("company_name"))
    if not name:
        return None, False, "missing company_name"

    existing = db.query(Company).filter(Company.name.ilike(name)).first()
    if existing:
        return existing, False, None

    lat = _parse_float(row.get("geofence_center_lat"))
    lng = _parse_float(row.get("geofence_center_lng"))
    radius = _parse_float(row.get("geofence_radius"))

    if internship_type == "onsite" and (lat is None or lng is None or radius is None):
        return None, False, (
            f"company '{name}' not found — onsite internship requires "
            f"geofence_center_lat / geofence_center_lng / geofence_radius"
        )

    company = Company(
        name=name,
        geofence_center_lat=lat,
        geofence_center_lng=lng,
        geofence_radius=radius,
        qr_master_secret=secrets.token_urlsafe(32),
    )
    db.add(company)
    db.flush()
    return company, True, None


def _get_or_create_internship(
    db: DBSession, company: Company, row: dict, internship_type: str
) -> tuple[Optional[Internship], bool, Optional[str]]:
    name = _norm(row.get("internship_name"))
    if not name:
        return None, False, "missing internship_name"

    existing = (
        db.query(Internship)
        .filter(
            Internship.company_id == company.id,
            Internship.name.ilike(name),
        )
        .first()
    )
    if existing:
        return existing, False, None

    start_d = _parse_date(row.get("internship_start_date"))
    end_d = _parse_date(row.get("internship_end_date"))
    if start_d is None or end_d is None:
        return None, False, (
            f"internship '{name}' not found — need internship_start_date / "
            f"internship_end_date to create it"
        )
    if end_d <= start_d:
        return None, False, "internship_end_date must be after internship_start_date"

    is_paid = _parse_bool(row.get("is_paid"))
    stipend = _parse_float(row.get("stipend_amount")) if is_paid else None
    daily_start = _parse_time(row.get("daily_start_time"), time(9, 0))
    daily_end = _parse_time(row.get("daily_end_time"), time(17, 0))

    internship = Internship(
        company_id=company.id,
        name=name,
        description=None,
        type=internship_type,
        start_date=datetime.combine(start_d, time.min),
        end_date=datetime.combine(end_d, time.min),
        daily_start_time=daily_start,
        daily_end_time=daily_end,
        is_paid=is_paid,
        stipend_amount=stipend,
        status="active",
    )
    db.add(internship)
    db.flush()
    return internship, True, None


def _ensure_assignment(db: DBSession, student: Student, internship: Internship):
    existing_active = (
        db.query(InternshipAssignment)
        .join(Internship)
        .filter(
            InternshipAssignment.student_id == student.id,
            InternshipAssignment.is_active == True,
            Internship.status == "active",
        )
        .first()
    )
    if existing_active:
        if existing_active.internship_id == internship.id:
            return existing_active, None, "existing"
        other = db.query(Internship).filter(Internship.id == existing_active.internship_id).first()
        return None, f"already assigned to active internship '{other.name if other else existing_active.internship_id}'", "conflict"

    assignment = InternshipAssignment(
        internship_id=internship.id,
        student_id=student.id,
        is_active=True,
    )
    db.add(assignment)
    db.flush()
    return assignment, None, "created"


# ---------------------------------------------------------------------------
# Main endpoint
# ---------------------------------------------------------------------------

@router.post("/bulk", response_model=BulkUploadResponse)
async def bulk_create_students(
    file: UploadFile = File(..., description="CSV with student + internship columns"),
    db: DBSession = Depends(get_db),
):
    # 1. Read file
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a .csv")
    try:
        content = await file.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read file: {e}")
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 2 MB)")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded CSV")

    # 2. Parse
    try:
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames is None:
            raise HTTPException(status_code=400, detail="CSV has no header row")
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns: {', '.join(sorted(missing))}. "
                       f"Required: student_id, name, email",
            )
        rows = list(reader)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid CSV: {e}")

    if not rows:
        raise HTTPException(status_code=400, detail="CSV has no data rows")
    if len(rows) > MAX_ROWS:
        raise HTTPException(status_code=400, detail=f"Too many rows ({len(rows)}); max {MAX_ROWS}")

    # 3. Shared hash
    try:
        shared_hash = bcrypt.hashpw(DEFAULT_PASSWORD.encode(), bcrypt.gensalt()).decode()
    except Exception as e:
        logger.exception("bcrypt failed")
        raise HTTPException(status_code=500, detail=f"Password hashing failed: {e}")

    # 4. Process
    results: list[BulkRowResult] = []
    created = skipped = errors = 0
    companies_created = internships_created = 0

    for idx, raw in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        sid = row.get("student_id", "")
        name = row.get("name", "")
        email = row.get("email", "")

        if not sid and not name and not email:
            continue

        if not sid:
            results.append(BulkRowResult(row=idx, status="error", reason="missing student_id")); errors += 1; continue
        if not name:
            results.append(BulkRowResult(row=idx, status="error", student_id=sid, reason="missing name")); errors += 1; continue
        if not email:
            results.append(BulkRowResult(row=idx, status="error", student_id=sid, reason="missing email")); errors += 1; continue
        if not EMAIL_RE.match(email):
            results.append(BulkRowResult(row=idx, status="error", student_id=sid, reason=f"invalid email: {email}")); errors += 1; continue

        existing_student = (
            db.query(Student)
            .filter((Student.student_id == sid) | (Student.email == email))
            .first()
        )
        if existing_student:
            reason = "student_id already exists" if existing_student.student_id == sid else "email already exists"
            results.append(BulkRowResult(
                row=idx, status="skipped", student_id=sid,
                student_pk=existing_student.id, reason=reason,
            ))
            skipped += 1
            continue

        # internship type — default onsite; validate if given
        itype_raw = _norm(row.get("internship_type")).lower()
        if not itype_raw:
            itype_raw = "onsite"
        if itype_raw not in VALID_TYPES:
            results.append(BulkRowResult(
                row=idx, status="error", student_id=sid,
                reason=f"invalid internship_type '{itype_raw}' (must be onsite or online)",
            ))
            errors += 1
            continue

        # per-row savepoint
        savepoint = db.begin_nested()
        try:
            company, comp_created, err = _get_or_create_company(db, row, itype_raw)
            if err:
                savepoint.rollback()
                results.append(BulkRowResult(row=idx, status="error", student_id=sid, reason=err))
                errors += 1
                continue

            internship = None
            int_created = False
            if _norm(row.get("internship_name")):
                internship, int_created, err = _get_or_create_internship(db, company, row, itype_raw)
                if err:
                    savepoint.rollback()
                    results.append(BulkRowResult(
                        row=idx, status="error", student_id=sid,
                        company_id=company.id if company else None,
                        reason=err,
                    ))
                    errors += 1
                    continue

            student = Student(
                student_id=sid,
                name=name,
                email=email,
                password_hash=shared_hash,
                company_id=company.id if company else None,
                is_active=True,
            )
            db.add(student)
            db.flush()

            assignment_id = None
            assign_note = ""
            if internship is not None:
                assignment, err, kind = _ensure_assignment(db, student, internship)
                if kind == "conflict":
                    savepoint.rollback()
                    results.append(BulkRowResult(
                        row=idx, status="error", student_id=sid,
                        reason=err,
                    ))
                    errors += 1
                    continue
                if kind == "existing":
                    assign_note = "already assigned to this internship"
                elif kind == "created":
                    assignment_id = assignment.id

            savepoint.commit()

            if comp_created:
                companies_created += 1
            if int_created:
                internships_created += 1

            results.append(BulkRowResult(
                row=idx, status="created", student_id=sid,
                student_pk=student.id,
                company_id=company.id if company else None,
                internship_id=internship.id if internship else None,
                assignment_id=assignment_id,
                reason=assign_note or None,
            ))
            created += 1

        except Exception as e:
            try:
                savepoint.rollback()
            except Exception:
                pass
            logger.exception(f"row {idx}: error")
            results.append(BulkRowResult(
                row=idx, status="error", student_id=sid,
                reason=f"unexpected error: {str(e)[:120]}",
            ))
            errors += 1

    # 5. Commit
    try:
        db.commit()
    except Exception as e:
        db.rollback()
        logger.exception("bulk commit failed")
        raise HTTPException(status_code=500, detail=f"Commit failed: {e}")

    logger.info(
        f"Bulk upload: total={len(rows)} created={created} skipped={skipped} "
        f"errors={errors} companies+={companies_created} internships+={internships_created}"
    )

    return BulkUploadResponse(
        total=len(rows),
        created=created,
        skipped=skipped,
        errors=errors,
        companies_created=companies_created,
        internships_created=internships_created,
        results=results,
    )