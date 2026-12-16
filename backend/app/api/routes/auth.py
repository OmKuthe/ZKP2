# backend/app/api/routes/auth.py
"""
Auth endpoints.

Step 5 changes:
  - JWT_SECRET now read from settings (which fails-fast on dev default in prod),
    not os.getenv directly. Was silently using "dev-secret" default.
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession
from datetime import datetime, timedelta, timezone
import jwt

from ...models import Student, Company
from ...core.database import get_db
from ...core.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin@123"


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


@router.post("/login", response_model=LoginResponse)
async def admin_login(request: LoginRequest):
    if request.username != ADMIN_USERNAME or request.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token_data = {
        "username": request.username,
        "role": "admin",
        "exp": datetime.now(timezone.utc) + timedelta(hours=24),
    }
    token = jwt.encode(token_data, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    return LoginResponse(access_token=token, role="admin")


class StudentLoginRequest(BaseModel):
    student_id: str


class StudentLoginResponse(BaseModel):
    student_id: str
    name: str
    email: str
    company_id: int | None = None
    company_name: str | None = None


@router.post("/student-login", response_model=StudentLoginResponse)
async def student_login(request: StudentLoginRequest, db: DBSession = Depends(get_db)):
    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student '{request.student_id}' not found")

    company = db.query(Company).filter(Company.id == student.company_id).first() if student.company_id else None

    return StudentLoginResponse(
        student_id=student.student_id,
        name=student.name,
        email=student.email,
        company_id=student.company_id,
        company_name=company.name if company else None,
    )