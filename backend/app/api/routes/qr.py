# backend/app/api/routes/qr.py
"""
QR token endpoints — V1 legacy flow.

Step 4: deleted /qr/entry + /qr/exit — they called HashChainService methods
  (generate_full_chain, verify_link, chain_length kwarg) that don't exist in
  the counter-based implementation. The live entry/exit flow is:
    POST /student/start-entry  → POST /student/complete-entry
    POST /student/start-exit   → POST /student/complete-exit
  /qr/request-qr kept for mobile QR regeneration if needed.
"""
from fastapi import APIRouter, HTTPException, Depends, Query

from ...services.qr_service import QRService
from ...schemas.qr import QRRequest, QRResponse
from ...models import Session, Student
from ...core.database import get_db
from sqlalchemy.orm import Session as DBSession
import time

router = APIRouter()

_qr_service = None


def get_qr_service() -> QRService:
    global _qr_service
    if _qr_service is None:
        _qr_service = QRService()
    return _qr_service


@router.post("/request-qr", response_model=QRResponse)
async def request_qr(
    request: QRRequest,
    purpose: str = Query("entry", description="'entry' or 'exit'"),
    qr_service: QRService = Depends(get_qr_service),
    db: DBSession = Depends(get_db)
):
    """Request a QR challenge."""
    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.company_id != request.company_id:
        raise HTTPException(status_code=403, detail="Student is not assigned to this company")

    active_session = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()

    if purpose == "entry":
        if active_session:
            raise HTTPException(status_code=400, detail="You already have an active session. Use exit QR to end it.")
    elif purpose == "exit":
        if not active_session:
            raise HTTPException(status_code=400, detail="No active session found. Use entry QR to start one.")
    else:
        raise HTTPException(status_code=400, detail="Invalid purpose. Use 'entry' or 'exit'")

    challenge = qr_service.generate_challenge(
        student_id=request.student_id,
        company_id=request.company_id,
        purpose=purpose
    )

    return QRResponse(
        qr_data={
            "student_id": challenge.student_id,
            "company_id": challenge.company_id,
            "token": challenge.token,
            "purpose": challenge.purpose,
            "timestamp": challenge.timestamp,
            "expires_at": challenge.expires_at,
        },
        expires_in=qr_service.challenge_ttl,
        message=f"QR challenge generated for {purpose}.",
    )


@router.get("/active/{student_id}")
async def get_active_session(
    student_id: str,
    db: DBSession = Depends(get_db)
):
    """Get active session for a student (legacy QR-namespaced copy)."""
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    session = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()
    if not session:
        return {"active": False, "session": None}

    return {
        "active": True,
        "session": {
            "session_id": session.session_id,
            "entry_time": session.entry_time,
            "status": session.status,
            "duration_minutes": int((time.time() - session.entry_time.timestamp()) / 60),
            "hash_counter": session.hash_counter,
            "hash_chain_length": session.hash_chain_length,
        },
    }


@router.get("/history/{student_id}")
async def get_session_history(
    student_id: str,
    limit: int = 10,
    db: DBSession = Depends(get_db)
):
    """Get session history for a student (legacy QR-namespaced copy)."""
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    sessions = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status != "active"
    ).order_by(Session.entry_time.desc()).limit(limit).all()

    return {
        "total": len(sessions),
        "sessions": [
            {
                "session_id": s.session_id,
                "entry_time": s.entry_time,
                "exit_time": s.exit_time,
                "duration_minutes": int(s.total_duration_seconds / 60) if s.total_duration_seconds else 0,
                "status": s.status,
            }
            for s in sessions
        ],
    }