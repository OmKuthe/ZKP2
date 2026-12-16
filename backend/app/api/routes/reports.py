# backend/app/api/routes/reports.py
"""
Report endpoints — CSV + IEEE attendance sheet.

Existing (kept):
  GET /v2/reports/student/{student_id}/sessions.csv
  GET /v2/reports/internship/{internship_id}/attendance.csv

New (Step 5 — Form No-YI-03):
  GET /v2/reports/ieee/student/{student_id}?internship_id=&from=&to=&format=html|csv
      One student's IEEE attendance sheet. format=html (default) is print-ready;
      format=csv returns per-day rows.

  GET /v2/reports/ieee/internship/{internship_id}?from=&to=
      Bulk CSV — Layout B: one row per (student, date).
      Column list: student_id, student_name, date, day_of_week, mark, has_session
"""
from __future__ import annotations

import csv
import io
import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session as DBSession

from ...models import (
    Student, Session, Company, Internship, InternshipAssignment, Anomaly,
)
from ...core.database import get_db
from ...services.attendance_report import (
    build_student_report,
    render_ieee_html,
    render_student_csv,
    render_internship_csv,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v2/reports", tags=["reports"])


# ---------------------------------------------------------------------------
# Helpers (existing session/attendance CSV)
# ---------------------------------------------------------------------------

def _csv_response(rows: list[list], header: list[str], filename: str) -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _fmt_dt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return str(v)


def _fmt_date(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    return str(v)


def _verification_bool(v) -> str:
    if v is True:  return "yes"
    if v is False: return "no"
    return ""


def _apply_date_filter(q, column, from_date: Optional[date], to_date: Optional[date]):
    if from_date is not None:
        q = q.filter(column >= datetime.combine(from_date, datetime.min.time()))
    if to_date is not None:
        q = q.filter(column < datetime.combine(to_date + timedelta(days=1), datetime.min.time()))
    return q


# ---------------------------------------------------------------------------
# Existing — Student sessions CSV
# ---------------------------------------------------------------------------

@router.get("/student/{student_id}/sessions.csv")
async def student_sessions_csv(
    student_id: str,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    db: DBSession = Depends(get_db),
):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found")

    q = db.query(Session).filter(Session.student_id == student.id)
    q = _apply_date_filter(q, Session.entry_time, from_date, to_date)
    sessions = q.order_by(desc(Session.entry_time)).all()

    header = [
        "session_id", "date", "entry_time_utc", "exit_time_utc",
        "duration_minutes", "status",
        "zkp_verified", "face_verified", "wifi_verified", "chain_verified",
        "overall_verified", "anomaly_count",
    ]

    rows: list[list] = []
    for s in sessions:
        anom_count = db.query(Anomaly).filter(Anomaly.session_id == s.id).count()
        rows.append([
            s.session_id,
            _fmt_date(s.entry_time),
            _fmt_dt(s.entry_time),
            _fmt_dt(s.exit_time),
            int((s.total_duration_seconds or 0) / 60) if s.total_duration_seconds else 0,
            s.status or "",
            _verification_bool(s.zkp_verified),
            _verification_bool(s.face_verified),
            _verification_bool(s.wifi_verified),
            _verification_bool(s.chain_verified),
            _verification_bool(s.overall_verified),
            anom_count,
        ])

    date_range = ""
    if from_date or to_date:
        date_range = f"_{from_date or 'start'}_{to_date or 'end'}"
    filename = f"student_{student.student_id}{date_range}_sessions.csv"

    return _csv_response(rows, header, filename)


# ---------------------------------------------------------------------------
# Existing — Internship-wide attendance CSV (session-level)
# ---------------------------------------------------------------------------

@router.get("/internship/{internship_id}/attendance.csv")
async def internship_attendance_csv(
    internship_id: int,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    db: DBSession = Depends(get_db),
):
    internship = db.query(Internship).filter(Internship.id == internship_id).first()
    if not internship:
        raise HTTPException(status_code=404, detail=f"Internship {internship_id} not found")

    assignments = (
        db.query(InternshipAssignment)
        .filter(InternshipAssignment.internship_id == internship_id)
        .all()
    )
    student_ids = [a.student_id for a in assignments]

    header = [
        "student_id", "student_name", "session_id", "date",
        "entry_time_utc", "exit_time_utc", "duration_minutes", "status",
        "zkp_verified", "face_verified", "wifi_verified", "chain_verified",
        "overall_verified", "anomaly_count",
    ]

    if not student_ids:
        return _csv_response([], header, f"internship_{internship_id}_attendance.csv")

    q = db.query(Session).filter(Session.student_id.in_(student_ids))
    q = _apply_date_filter(q, Session.entry_time, from_date, to_date)
    sessions = q.all()

    students = db.query(Student).filter(Student.id.in_(student_ids)).all()
    student_by_pk = {s.id: s for s in students}

    def sort_key(s):
        st = student_by_pk.get(s.student_id)
        return (st.student_id if st else "", s.entry_time or datetime.min)

    sessions.sort(key=sort_key)

    rows: list[list] = []
    for s in sessions:
        st = student_by_pk.get(s.student_id)
        anom_count = db.query(Anomaly).filter(Anomaly.session_id == s.id).count()
        rows.append([
            st.student_id if st else "",
            st.name if st else "",
            s.session_id,
            _fmt_date(s.entry_time),
            _fmt_dt(s.entry_time),
            _fmt_dt(s.exit_time),
            int((s.total_duration_seconds or 0) / 60) if s.total_duration_seconds else 0,
            s.status or "",
            _verification_bool(s.zkp_verified),
            _verification_bool(s.face_verified),
            _verification_bool(s.wifi_verified),
            _verification_bool(s.chain_verified),
            _verification_bool(s.overall_verified),
            anom_count,
        ])

    date_range = ""
    if from_date or to_date:
        date_range = f"_{from_date or 'start'}_{to_date or 'end'}"
    filename = f"internship_{internship_id}{date_range}_attendance.csv"

    return _csv_response(rows, header, filename)


# ---------------------------------------------------------------------------
# NEW — IEEE single-student sheet (HTML or CSV)
# ---------------------------------------------------------------------------

@router.get("/ieee/student/{student_id}")
async def ieee_student_sheet(
    student_id: str,
    internship_id: Optional[int] = Query(None, description="Defaults to the student's active internship"),
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    format: str = Query("html", pattern="^(html|csv)$"),
    db: DBSession = Depends(get_db),
):
    """
    Form No-YI-03 attendance sheet for one student.

    - format=html (default): print-ready HTML
    - format=csv: per-day rows (date, day_of_week, mark, has_session)
    """
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found")

    # Resolve internship
    if internship_id:
        internship = db.query(Internship).filter(Internship.id == internship_id).first()
    else:
        assignment = (
            db.query(InternshipAssignment)
            .join(Internship)
            .filter(
                InternshipAssignment.student_id == student.id,
                InternshipAssignment.is_active == True,
            )
            .first()
        )
        internship = (
            db.query(Internship).filter(Internship.id == assignment.internship_id).first()
            if assignment else None
        )
    if not internship:
        raise HTTPException(status_code=404, detail="No internship found for this student")

    company = db.query(Company).filter(Company.id == internship.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    report = build_student_report(db, student, internship, company, from_date, to_date)

    if format == "csv":
        csv_body = render_student_csv(report)
        filename = f"ieee_attendance_{student.student_id}.csv"
        return StreamingResponse(
            iter([csv_body]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # default: HTML
    html = render_ieee_html(report)
    return HTMLResponse(content=html)


# ---------------------------------------------------------------------------
# NEW — IEEE internship bulk CSV (Layout B: per student-day)
# ---------------------------------------------------------------------------

@router.get("/ieee/internship/{internship_id}")
async def ieee_internship_bulk_csv(
    internship_id: int,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    db: DBSession = Depends(get_db),
):
    """
    Bulk IEEE attendance CSV for an internship — one row per (student, date).

    Columns: student_id, student_name, date, day_of_week, mark, has_session
    """
    internship = db.query(Internship).filter(Internship.id == internship_id).first()
    if not internship:
        raise HTTPException(status_code=404, detail=f"Internship {internship_id} not found")

    company = db.query(Company).filter(Company.id == internship.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    csv_body = render_internship_csv(db, internship, company, from_date, to_date)
    filename = f"ieee_attendance_internship_{internship_id}.csv"

    return StreamingResponse(
        iter([csv_body]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )