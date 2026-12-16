# backend/app/schemas/auth.py
"""
Authentication schemas

Step 1C: removed dead StudentCreate — a duplicate of schemas/student.py's
  StudentCreate (different shape: required company_id). No route uses this
  one; admin.py imports the schemas/student.py version.
"""
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    """Login request"""
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    """Login response"""
    access_token: str
    token_type: str = "bearer"
    student_id: str
    name: str