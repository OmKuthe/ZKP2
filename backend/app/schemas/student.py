# backend/app/schemas/student.py
"""
Student schemas

Step 4: added ReverifyGeofenceRequest / ReverifyGeofenceResponse for the
  new POST /student/reverify-geofence endpoint (chain-break recovery flow).

Step 6 (mobile pass): added `session_closed: bool = False` to
  ContinuityCheckResponse. The route sets it True when a failed hash check
  also closes the session (chain_break branch) — mobile uses this to stop
  the verification loop and prompt the user.
"""
from pydantic import BaseModel, EmailStr
from typing import Optional, Dict, Any, List


# ---------- Student CRUD ----------

class StudentCreate(BaseModel):
    student_id: str
    name: str
    email: EmailStr
    password: str
    company_id: Optional[int] = None


class StudentResponse(BaseModel):
    """Student response"""
    id: int
    student_id: str
    name: str
    email: EmailStr
    company_id: Optional[int] = None
    is_active: bool

    class Config:
        from_attributes = True


class StudentUpdate(BaseModel):
    """Update student"""
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    company_id: Optional[int] = None
    is_active: Optional[bool] = None


# ---------- GPS Verification ----------

class GPSVerificationRequest(BaseModel):
    student_id: str
    latitude: float
    longitude: float


class GPSVerificationResponse(BaseModel):
    verified: bool
    message: str
    distance: Optional[float] = None
    max_distance: Optional[float] = None
    qr_token: Optional[str] = None
    qr_payload: Optional[Dict] = None


# ---------- Student Entry / Exit ----------

class StudentEntryRequest(BaseModel):
    student_id: str
    company_id: int
    qr_token: str
    zk_proof: Optional[Dict[str, Any]] = None
    hash_chain_link: Optional[str] = None
    face_verified: Optional[bool] = None
    zkp_public_signals: Optional[List[str]] = None
    zkp_actual_distance: Optional[float] = None
    zkp_radius: Optional[float] = None


class StudentEntryResponse(BaseModel):
    session_id: str
    message: str
    entry_time: int
    seed: Optional[str] = None


# ---------- Phase 2B: Continuity Check ----------

class ContinuityCheckRequest(BaseModel):
    session_id: str
    hash_link: str
    timestamp: int


class ContinuityCheckResponse(BaseModel):
    verified: bool
    message: str
    next_check_seconds: int
    current_index: int
    # NEW (Step 6): True when a failed continuity check also ended the session
    # (chain_break). Mobile uses this to stop the loop + prompt the user to
    # re-check-in. False on normal responses (both verified=True and
    # verified=False-without-close).
    session_closed: bool = False


# ---------- Step 4: Re-verify Geofence (chain-break recovery) ----------

class ReverifyGeofenceRequest(BaseModel):
    """Mobile sends GPS after a chain-break closes the session."""
    student_id: str
    latitude: float
    longitude: float
    face_verified: Optional[bool] = None


class ReverifyGeofenceResponse(BaseModel):
    """Result of re-verifying geofence + starting a fresh session."""
    verified: bool
    message: str
    session_id: Optional[str] = None
    seed: Optional[str] = None
    entry_time: Optional[int] = None
    actual_distance: Optional[float] = None
    radius: Optional[float] = None


# ==================== Environment Commitment ====================

class EnvironmentCommitmentRequest(BaseModel):
    session_id: str
    commitment: str
    timestamp: int


class EnvironmentCommitmentResponse(BaseModel):
    stored: bool
    message: str


class EnvironmentCheckRequest(BaseModel):
    session_id: str
    current_commitment: str
    timestamp: int


class EnvironmentCheckResponse(BaseModel):
    verified: bool
    overlap: float
    message: str