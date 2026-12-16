# backend/app/api/routes/admin.py
"""
Admin APIs - Company and Student Management.

Step 5 changes:
  - create_company: qr_master_secret is now a cryptographically secure
    random value (secrets.token_urlsafe(32)), not derived from company
    name. Previously any guessable name-derived string.
  - (All Step 3 changes retained: unified Anomaly.status workflow,
    Company.geofence_radius, closed-vs-completed session status.)
"""
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import func, desc
from datetime import datetime, timezone
from typing import Optional, List
import secrets

from ...models import Student, Company, Session, Anomaly, Internship, InternshipAssignment
from ...core.database import get_db
from ...schemas.admin import (
    CompanySummary,
    StudentSummary,
    SessionSummary,
    AnomalySummary,
    DashboardStats,
    CompanyListResponse,
    StudentListResponse,
    SessionListResponse,
)
from ...schemas.company import CompanyCreate, CompanyResponse
from ...schemas.student import StudentCreate, StudentResponse
import bcrypt

router = APIRouter(prefix="/admin", tags=["admin"])


# ==================== Company CRUD ====================

@router.post("/companies", response_model=CompanyResponse)
async def create_company(
    request: CompanyCreate,
    db: DBSession = Depends(get_db)
):
    """Create a new company. qr_master_secret is a secure random string."""
    company = Company(
        name=request.name,
        geofence_center_lat=request.geofence_center_lat,
        geofence_center_lng=request.geofence_center_lng,
        geofence_radius=request.geofence_radius,
        qr_master_secret=secrets.token_urlsafe(32),   # ⭐ Step 5
    )
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


@router.get("/companies", response_model=CompanyListResponse)
async def get_companies(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db)
):
    offset = (page - 1) * limit
    companies = db.query(Company).filter(Company.is_active == True).offset(offset).limit(limit).all()
    total = db.query(Company).filter(Company.is_active == True).count()

    results = []
    for company in companies:
        student_count = db.query(Student).filter(
            Student.company_id == company.id,
            Student.is_active == True
        ).count()
        active_sessions = db.query(Session).filter(
            Session.company_id == company.id,
            Session.status == "active"
        ).count()
        results.append(CompanySummary(
            id=company.id,
            name=company.name,
            student_count=student_count,
            active_sessions=active_sessions,
            geofence_radius=company.geofence_radius,
            is_active=company.is_active,
            created_at=company.created_at,
        ))

    return CompanyListResponse(companies=results, total=total, page=page, limit=limit)


@router.get("/companies/{company_id}", response_model=CompanyResponse)
async def get_company(company_id: int, db: DBSession = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.put("/companies/{company_id}", response_model=CompanyResponse)
async def update_company(
    company_id: int,
    request: CompanyCreate,
    db: DBSession = Depends(get_db)
):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    company.name = request.name
    company.geofence_center_lat = request.geofence_center_lat
    company.geofence_center_lng = request.geofence_center_lng
    company.geofence_radius = request.geofence_radius

    db.commit()
    db.refresh(company)
    return company


# ==================== Student CRUD ====================

@router.post("/students", response_model=StudentResponse)
async def create_student(request: StudentCreate, db: DBSession = Depends(get_db)):
    existing = db.query(Student).filter(Student.student_id == request.student_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Student ID already exists")

    hashed = bcrypt.hashpw(request.password.encode(), bcrypt.gensalt())

    student = Student(
        student_id=request.student_id,
        name=request.name,
        email=request.email,
        password_hash=hashed.decode(),
        company_id=request.company_id
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    return student


@router.get("/students", response_model=StudentListResponse)
async def get_students(
    company_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db)
):
    offset = (page - 1) * limit
    query = db.query(Student).filter(Student.is_active == True)
    if company_id:
        query = query.filter(Student.company_id == company_id)

    students = query.offset(offset).limit(limit).all()
    total = query.count()

    results = []
    for student in students:
        company = db.query(Company).filter(Company.id == student.company_id).first()
        active_session = db.query(Session).filter(
            Session.student_id == student.id,
            Session.status == "active"
        ).first()
        results.append(StudentSummary(
            id=student.id,
            student_id=student.student_id,
            name=student.name,
            email=student.email,
            company_name=company.name if company else None,
            has_active_session=active_session is not None,
            created_at=student.created_at,
        ))

    return StudentListResponse(students=results, total=total, page=page, limit=limit)


@router.get("/students/{student_id}", response_model=StudentResponse)
async def get_student(student_id: str, db: DBSession = Depends(get_db)):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


@router.put("/students/{student_id}")
async def update_student(
    student_id: str,
    request: StudentCreate,
    db: DBSession = Depends(get_db)
):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    student.name = request.name
    student.email = request.email
    if request.company_id:
        student.company_id = request.company_id

    db.commit()
    db.refresh(student)
    return student


@router.delete("/students/{student_id}")
async def delete_student(student_id: str, db: DBSession = Depends(get_db)):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    assignment = db.query(InternshipAssignment).join(Internship).filter(
        InternshipAssignment.student_id == student.id,
        Internship.status == "active",
        InternshipAssignment.is_active == True
    ).first()
    if assignment:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete student. They are currently assigned to an active internship."
        )

    student.is_active = False
    db.commit()
    return {"message": f"Student {student_id} deleted successfully"}


# ==================== Dashboard Stats ====================

@router.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats(db: DBSession = Depends(get_db)):
    total_companies = db.query(Company).filter(Company.is_active == True).count()
    total_students = db.query(Student).filter(Student.is_active == True).count()

    today = datetime.now().date()
    active_sessions = db.query(Session).filter(
        Session.status == "active",
        func.date(Session.entry_time) == today
    ).count()
    completed_sessions = db.query(Session).filter(
        Session.status == "closed",
        func.date(Session.entry_time) == today
    ).count()

    unresolved_anomalies = db.query(Anomaly).filter(Anomaly.status == "open").count()

    total_today = active_sessions + completed_sessions
    attendance_rate = (completed_sessions / total_today * 100) if total_today > 0 else 0

    return DashboardStats(
        total_companies=total_companies,
        total_students=total_students,
        active_sessions=active_sessions,
        completed_sessions=completed_sessions,
        attendance_rate=round(attendance_rate, 1),
        unresolved_anomalies=unresolved_anomalies,
    )


# ==================== Sessions ====================

@router.get("/sessions", response_model=SessionListResponse)
async def get_sessions(
    company_id: Optional[int] = Query(None),
    student_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db)
):
    offset = (page - 1) * limit
    query = db.query(Session)

    if company_id:
        query = query.filter(Session.company_id == company_id)
    if student_id:
        query = query.filter(Session.student_id == student_id)
    if status:
        query = query.filter(Session.status == status)

    sessions = query.order_by(desc(Session.entry_time)).offset(offset).limit(limit).all()
    total = query.count()

    results = []
    for session in sessions:
        student = db.query(Student).filter(Student.id == session.student_id).first()
        company = db.query(Company).filter(Company.id == session.company_id).first()
        duration_minutes = int(session.total_duration_seconds / 60) if session.total_duration_seconds else 0
        has_anomaly = db.query(Anomaly).filter(Anomaly.session_id == session.id).count() > 0
        results.append(SessionSummary(
            id=session.id,
            session_id=session.session_id,
            student_name=student.name if student else None,
            student_id=student.student_id if student else None,
            company_name=company.name if company else None,
            entry_time=session.entry_time,
            exit_time=session.exit_time,
            duration_minutes=duration_minutes,
            status=session.status,
            has_anomaly=has_anomaly,
            created_at=session.created_at,
        ))

    return SessionListResponse(sessions=results, total=total, page=page, limit=limit)


# ==================== Anomalies ====================

@router.get("/anomalies", response_model=List[AnomalySummary])
async def get_anomalies(
    resolved: Optional[bool] = Query(None),
    db: DBSession = Depends(get_db)
):
    query = db.query(Anomaly)
    if resolved is not None:
        if resolved:
            query = query.filter(Anomaly.status == "resolved")
        else:
            query = query.filter(Anomaly.status != "resolved")

    anomalies = query.order_by(desc(Anomaly.created_at)).all()

    results = []
    for anomaly in anomalies:
        student = db.query(Student).filter(Student.id == anomaly.student_id).first()
        company = db.query(Company).filter(Company.id == anomaly.company_id).first()
        results.append(AnomalySummary(
            id=anomaly.id,
            type=anomaly.type,
            severity=anomaly.severity,
            description=anomaly.description,
            student_name=student.name if student else None,
            company_name=company.name if company else None,
            status=anomaly.status,
            resolved=(anomaly.status == "resolved"),
            created_at=anomaly.created_at,
        ))

    return results


@router.post("/anomalies/{anomaly_id}/resolve")
async def resolve_anomaly(anomaly_id: int, db: DBSession = Depends(get_db)):
    anomaly = db.query(Anomaly).filter(Anomaly.id == anomaly_id).first()
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    anomaly.status = "resolved"
    anomaly.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Anomaly resolved", "anomaly_id": anomaly_id, "status": "resolved"}