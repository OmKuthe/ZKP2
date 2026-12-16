# backend/app/api/routes/manager.py
"""
Manager Dashboard — internships + students (JWT-protected).

Step 5 changes:
  - validate_jwt_token reads JWT_SECRET / JWT_ALGORITHM from settings
    (fails-fast on dev default in prod — no more silent 'dev-secret').
"""
from fastapi import APIRouter, HTTPException, Depends, Header
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import func
from datetime import datetime, date, timedelta
from typing import Optional
import jwt
import os

from ...models import Internship, Company, Student, InternshipAssignment
from ...core.database import get_db
from ...core.config import settings

router = APIRouter(prefix="/manager", tags=["manager"])


def validate_jwt_token(token: str):
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return {
            "username": payload.get("username"),
            "role": payload.get("role"),
        }
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
    except Exception:
        return None


@router.get("/dashboard")
async def get_manager_dashboard(
    authorization: str = Header(None),
    db: DBSession = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization header")

    token = authorization.replace("Bearer ", "")
    user = validate_jwt_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    internships = db.query(Internship).filter(Internship.status == "active").all()
    result = []
    for internship in internships:
        company = db.query(Company).filter(Company.id == internship.company_id).first()
        student_count = db.query(InternshipAssignment).filter(
            InternshipAssignment.internship_id == internship.id,
            InternshipAssignment.is_active == True
        ).count()

        assignments = db.query(InternshipAssignment).filter(
            InternshipAssignment.internship_id == internship.id,
            InternshipAssignment.is_active == True
        ).limit(5).all()

        student_names = []
        for assignment in assignments:
            student = db.query(Student).filter(Student.id == assignment.student_id).first()
            if student:
                student_names.append(student.name)

        result.append({
            "id": internship.id,
            "name": internship.name,
            "company_name": company.name if company else "Unknown",
            "description": internship.description,
            "start_date": internship.start_date,
            "end_date": internship.end_date,
            "daily_start_time": str(internship.daily_start_time) if internship.daily_start_time else None,
            "daily_end_time": str(internship.daily_end_time) if internship.daily_end_time else None,
            "is_paid": internship.is_paid,
            "stipend_amount": internship.stipend_amount,
            "status": internship.status,
            "student_count": student_count,
            "preview_students": student_names[:5],
            "remaining_students": max(0, student_count - 5),
        })

    return {"total_internships": len(result), "internships": result}


@router.get("/internship/{internship_id}")
async def get_manager_internship_detail(
    internship_id: int,
    authorization: str = Header(None),
    db: DBSession = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization header")

    token = authorization.replace("Bearer ", "")
    user = validate_jwt_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    internship = db.query(Internship).filter(Internship.id == internship_id).first()
    if not internship:
        raise HTTPException(status_code=404, detail="Internship not found")

    company = db.query(Company).filter(Company.id == internship.company_id).first()
    assignments = db.query(InternshipAssignment).filter(
        InternshipAssignment.internship_id == internship.id,
        InternshipAssignment.is_active == True
    ).all()

    students = []
    for assignment in assignments:
        student = db.query(Student).filter(Student.id == assignment.student_id).first()
        if student:
            students.append({
                "id": student.id,
                "student_id": student.student_id,
                "name": student.name,
                "email": student.email,
                "assigned_at": assignment.assigned_at if hasattr(assignment, "assigned_at") else None,
            })

    return {
        "internship": {
            "id": internship.id,
            "name": internship.name,
            "description": internship.description,
            "company_name": company.name if company else "Unknown",
            "company_id": internship.company_id,
            "start_date": internship.start_date,
            "end_date": internship.end_date,
            "daily_start_time": str(internship.daily_start_time) if internship.daily_start_time else None,
            "daily_end_time": str(internship.daily_end_time) if internship.daily_end_time else None,
            "is_paid": internship.is_paid,
            "stipend_amount": internship.stipend_amount,
            "status": internship.status,
            "created_at": internship.created_at,
        },
        "students": students,
        "total_students": len(students),
    }


@router.get("/internship/{internship_id}/available-students")
async def get_available_students(
    internship_id: int,
    authorization: str = Header(None),
    db: DBSession = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization header")

    token = authorization.replace("Bearer ", "")
    user = validate_jwt_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    all_students = db.query(Student).filter(Student.is_active == True).all()
    assigned_ids = db.query(InternshipAssignment.student_id).join(Internship).filter(
        Internship.status == "active",
        InternshipAssignment.is_active == True
    ).distinct().all()
    assigned_id_set = {id[0] for id in assigned_ids}

    available = []
    for student in all_students:
        if student.id not in assigned_id_set:
            available.append({
                "id": student.id,
                "student_id": student.student_id,
                "name": student.name,
                "email": student.email,
            })

    return {"available_students": available, "total_available": len(available)}