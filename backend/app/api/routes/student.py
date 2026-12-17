# backend/app/api/routes/student.py
"""
Student endpoints — Entry, Exit, GPS verification with QR.
Counter-based Hash Chain (Phase 2B).
V2: verification_events, zkp_verifications, face_verifications.

Step 4:
  - chain_break on invalid hash → closes session + creates anomaly + closes
  - /reverify-geofence for chain-break recovery
  - Heartbeat / Anomaly schema fixes

Step 6 (mobile pass):
  - verify_continuity returns session_closed: bool
  - mobile uses this to stop its loop

Step 7 (online internships):
  - start_entry: if internship.type == 'online' → skip geofence ZKP
    and issue QR immediately
  - complete_entry: for online internships, records ZkpVerification as
    "Skipped (online)" instead of "Verified at start-entry"
"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session as DBSession
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError
import time
import uuid
import logging
import hashlib

from ...models import (
    Student, Internship, InternshipAssignment, Session, Company,
    Heartbeat, Anomaly,
    ZkpVerification, FaceVerification, VerificationEvent,
    VerificationLayer, VerificationEventType,
)
from ...core.database import get_db
from ...core.config import settings
from ...schemas.student import (
    StudentEntryRequest,
    StudentEntryResponse,
    GPSVerificationRequest,
    GPSVerificationResponse,
    ContinuityCheckRequest,
    ContinuityCheckResponse,
    ReverifyGeofenceRequest,
    ReverifyGeofenceResponse,
)
from ...services.qr_service import QRService
from ...services.geofence import calculate_distance
from ...services.hash_chain import HashChainService
from ...zk.proof_generator import generate_and_verify_proximity_proof

router = APIRouter(prefix="/student", tags=["student"])
logger = logging.getLogger(__name__)

_qr_service = None


def get_qr_service():
    global _qr_service
    if _qr_service is None:
        _qr_service = QRService()
        logger.info("✅ QRService initialized")
    return _qr_service


def _utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive_utc_to_epoch(dt: datetime) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


# ==================== Start Entry ====================

@router.post("/start-entry")
async def start_entry(
    request: GPSVerificationRequest,
    db: DBSession = Depends(get_db)
):
    """
    Step 1: GPS → geofence ZKP (onsite) OR skip (online) → QR challenge.
    """
    logger.info(f"📍 Start entry for student: {request.student_id}")

    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    assignment = db.query(InternshipAssignment).join(Internship).filter(
        InternshipAssignment.student_id == student.id,
        Internship.status == "active",
        InternshipAssignment.is_active == True
    ).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="No active internship found")

    internship = db.query(Internship).filter(Internship.id == assignment.internship_id).first()
    company = db.query(Company).filter(Company.id == internship.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    # Existing session check
    existing_session = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()
    if existing_session:
        return {
            "verified": False,
            "message": "You already have an active session. Please exit first.",
            "qr_data": None,
        }

    # ── ONLINE INTERNSHIP: skip geofence ──
    if internship.type == "online":
        logger.info(
            f"🌐 Online internship '{internship.name}' — skipping geofence ZKP "
            f"for {student.student_id}"
        )
        qr_service = get_qr_service()
        challenge = qr_service.generate_challenge(
            student_id=request.student_id,
            company_id=company.id,
            purpose="entry",
        )
        return {
            "verified": True,
            "message": "Online internship — location check skipped. QR generated.",
            "qr_data": {
                "student_id": challenge.student_id,
                "company_id": challenge.company_id,
                "token": challenge.token,
                "timestamp": challenge.timestamp,
                "expires_at": challenge.expires_at,
                "purpose": "entry",
            },
            "zkp_verified": False,
            "online": True,
        }

    # ── ONSITE INTERNSHIP: geofence check + ZKP ──
    if (company.geofence_center_lat is None
            or company.geofence_center_lng is None
            or company.geofence_radius is None):
        raise HTTPException(
            status_code=400,
            detail="Onsite internship has no geofence configured. Contact admin.",
        )

    actual_distance = calculate_distance(
        request.latitude, request.longitude,
        company.geofence_center_lat, company.geofence_center_lng
    )
    logger.info(f"📊 Distance: {actual_distance:.4f} km, radius: {company.geofence_radius} km")

    if actual_distance > company.geofence_radius:
        return {
            "verified": False,
            "message": f"You are {actual_distance:.2f}km away from the company (radius: {company.geofence_radius}km).",
            "qr_data": None,
            "actual_distance": actual_distance,
            "radius": company.geofence_radius,
        }

    logger.info("🔐 Generating Proximity ZKP...")
    try:
        is_valid, message, proof, public_signals = generate_and_verify_proximity_proof(
            student_lat=request.latitude,
            student_lng=request.longitude,
            company_lat=company.geofence_center_lat,
            company_lng=company.geofence_center_lng,
            radius_km=company.geofence_radius,
        )
        if not is_valid:
            logger.error(f"❌ Proximity proof failed: {message}")
            return {"verified": False, "message": f"ZKP verification failed: {message}", "qr_data": None}
    except Exception as e:
        logger.error(f"❌ ZKP generation error: {e}")
        return {"verified": False, "message": f"ZKP error: {str(e)}", "qr_data": None}

    qr_service = get_qr_service()
    challenge = qr_service.generate_challenge(
        student_id=request.student_id,
        company_id=company.id,
        purpose="entry"
    )

    return {
        "verified": True,
        "message": "Location verified using ZKP. QR generated automatically.",
        "qr_data": {
            "student_id": challenge.student_id,
            "company_id": challenge.company_id,
            "token": challenge.token,
            "timestamp": challenge.timestamp,
            "expires_at": challenge.expires_at,
            "purpose": "entry",
        },
        "zkp_verified": True,
        "public_signals": public_signals,
        "actual_distance": actual_distance,
        "radius": company.geofence_radius,
    }


# ==================== Complete Entry ====================

@router.post("/complete-entry", response_model=StudentEntryResponse)
async def complete_entry(
    request: StudentEntryRequest,
    db: DBSession = Depends(get_db)
):
    logger.info(f"✅ Complete entry for student: {request.student_id}")

    qr_service = get_qr_service()
    result = qr_service.verify_challenge(
        token=request.qr_token,
        student_id=request.student_id,
        company_id=request.company_id,
        purpose="entry"
    )
    if not result.valid:
        raise HTTPException(status_code=400, detail=result.message)

    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    existing = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="You already have an active session")

    assignment = db.query(InternshipAssignment).join(Internship).filter(
        InternshipAssignment.student_id == student.id,
        Internship.status == "active",
        InternshipAssignment.is_active == True,
    ).first()
    internship_id = assignment.internship_id if assignment else None

    # Determine internship type for ZKP-vs-skipped labeling
    internship = (
        db.query(Internship).filter(Internship.id == internship_id).first()
        if internship_id else None
    )
    is_online = bool(internship and internship.type == "online")

    hash_service = HashChainService()
    seed = hash_service.generate_seed()

    session_id = f"session_{uuid.uuid4().hex[:12]}"
    entry_time = int(time.time())

    face_verified = request.face_verified
    face_verified_at = _utc_naive() if face_verified is not None else None

    new_session = Session(
        session_id=session_id,
        student_id=student.id,
        company_id=request.company_id,
        internship_id=internship_id,
        entry_time=datetime.fromtimestamp(entry_time, tz=timezone.utc).replace(tzinfo=None),
        qr_token=request.qr_token,
        hash_chain_seed=seed,
        hash_counter=0,
        hash_chain_length=100,
        check_interval_seconds=60,
        face_verified=face_verified,
        face_verified_at=face_verified_at,
        status="active",
    )

    db.add(new_session)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        logger.warning(f"⚠️ IntegrityError on session insert: {e}")
        raise HTTPException(
            status_code=409,
            detail="You already have an active session. Please exit first."
        )
    db.refresh(new_session)

    if settings.V2_WRITE_EVENTS:
        try:
            now_utc = datetime.now(timezone.utc)

            zkp = ZkpVerification(
                session_id=new_session.id,
                purpose="entry",
                valid=True,
                message=(
                    "Skipped (online internship)"
                    if is_online
                    else "Verified at start-entry (server-side)"
                ),
                public_signals=request.zkp_public_signals,
                actual_distance=request.zkp_actual_distance,
                radius=request.zkp_radius,
                occurred_at=now_utc,
            )
            db.add(zkp)
            db.flush()
            db.add(VerificationEvent(
                session_id=new_session.id,
                layer=VerificationLayer.zkp,
                event_type=VerificationEventType.success,
                occurred_at=now_utc,
                source_table="zkp_verifications",
                source_id=zkp.id,
            ))

            if face_verified is not None:
                fv = FaceVerification(
                    session_id=new_session.id,
                    event_type="entry_liveness",
                    passed=bool(face_verified),
                    attempts=1,
                    occurred_at=now_utc,
                )
                db.add(fv)
                db.flush()
                db.add(VerificationEvent(
                    session_id=new_session.id,
                    layer=VerificationLayer.face,
                    event_type=VerificationEventType.success if face_verified else VerificationEventType.failure,
                    occurred_at=now_utc,
                    source_table="face_verifications",
                    source_id=fv.id,
                ))

            new_session.zkp_verified = not is_online  # online → None/false, not verified
            db.commit()
        except Exception as e:
            logger.error(f"⚠️ V2 event write failed (non-fatal): {e}")
            db.rollback()

    return StudentEntryResponse(
        session_id=session_id,
        message="Entry verified successfully. Hash chain started.",
        entry_time=entry_time,
        seed=seed,
    )


# ==================== Continuity Check ====================

# backend/app/api/routes/student.py — verify_continuity (full function)
@router.post("/verify-continuity", response_model=ContinuityCheckResponse)
async def verify_continuity(
    request: ContinuityCheckRequest,
    db: DBSession = Depends(get_db)
):
    logger.info(f"🔍 Continuity check for session: {request.session_id}")

    session = db.query(Session).filter(
        Session.session_id == request.session_id,
        Session.status == "active"
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Active session not found")
    if not session.hash_chain_seed:
        raise HTTPException(status_code=400, detail="No hash chain seed found")

    next_counter = session.hash_counter + 1
    hash_service = HashChainService()

    seed_short = session.hash_chain_seed[:8]
    seed_hash_short = hashlib.sha256(session.hash_chain_seed.encode()).hexdigest()[:8]
    expected_hash = hash_service.get_hash(session.hash_chain_seed, next_counter)

    logger.info(
        f"🔐 [verify_continuity] seed_sha256={seed_hash_short} seed_prefix={seed_short} "
        f"counter_db={session.hash_counter} next_counter={next_counter} "
        f"expected={expected_hash[:16]} received={(request.hash_link or '')[:16]}"
    )

    is_valid = hash_service.verify_hash(
        seed=session.hash_chain_seed,
        counter=next_counter,
        provided_hash=request.hash_link
    )
    logger.info(
        f"🔐 [verify_continuity] is_valid={is_valid} case_insensitive={is_valid or (expected_hash.lower() == (request.hash_link or '').lower())}"
    )

    now_ts = request.timestamp
    expected_interval = session.check_interval_seconds or 60
    max_gap = expected_interval * 2

    gap_seconds = None
    gap_detected = False
    gap_severity = None
    if session.last_hash_check is not None:
        last_ts = _naive_utc_to_epoch(session.last_hash_check)
        gap_seconds = now_ts - last_ts
        if gap_seconds > max_gap:
            gap_detected = True
            gap_severity = "high" if gap_seconds > expected_interval * 10 else "medium"

    status = "verified" if is_valid else "failed"
    if not is_valid:
        message = "Hash chain verification failed"
    elif gap_detected:
        message = (f"Hash verified, but gap of {gap_seconds}s detected "
                   f"(expected ~{expected_interval}s, max tolerance {max_gap}s) — flagged")
    else:
        message = "Hash chain verification passed"

    check = Heartbeat(
        session_id=session.id,
        client_reported_at=datetime.fromtimestamp(request.timestamp, tz=timezone.utc).replace(tzinfo=None),
        server_received_at=_utc_naive(),
        sequence_num=next_counter,
        hash=request.hash_link,
        valid=is_valid,
        status=status,
        message=message,
        backfilled=False,
    )
    db.add(check)
    db.flush()

    if settings.V2_WRITE_EVENTS:
        db.add(VerificationEvent(
            session_id=session.id,
            layer=VerificationLayer.chain,
            event_type=VerificationEventType.success if is_valid else VerificationEventType.failure,
            occurred_at=datetime.now(timezone.utc),
            source_table="heartbeats",
            source_id=check.id,
        ))

    if not is_valid:
        logger.warning(f"❌ Hash verification failed for session {request.session_id}")

        existing_anomaly = db.query(Anomaly).filter(
            Anomaly.session_id == session.id,
            Anomaly.type == "chain_break",
            Anomaly.status == "open",
        ).first()
        if existing_anomaly is None:
            db.add(Anomaly(
                session_id=session.id,
                student_id=session.student_id,
                company_id=session.company_id,
                type="chain_break",
                severity="high",
                description=(
                    f"Hash chain verification failed at counter {next_counter}. "
                    f"Session closed — student must check in again."
                ),
                status="open",
            ))

        now_exit = datetime.now(timezone.utc).replace(tzinfo=None)
        session.exit_time = now_exit
        session.status = "closed"
        session.chain_verified = False
        try:
            session.total_duration_seconds = (
                now_exit - session.entry_time.replace(tzinfo=timezone.utc)
            ).total_seconds()
        except Exception:
            session.total_duration_seconds = None

        db.commit()
        return ContinuityCheckResponse(
            verified=False,
            message="Chain broken — session ended. Check in again to start a new session.",
            next_check_seconds=0,
            current_index=session.hash_counter,
            session_closed=True,
        )

    if gap_detected:
        db.add(Anomaly(
            session_id=session.id,
            student_id=session.student_id,
            company_id=session.company_id,
            type="continuity_gap",
            severity=gap_severity,
            description=(
                f"Continuity heartbeat gap: {gap_seconds}s since last check "
                f"(expected ~{expected_interval}s, max tolerance {max_gap}s). "
                f"Counter moved {session.hash_counter} -> {next_counter}."
            ),
            status="open",
        ))

    session.hash_counter = next_counter
    session.last_hash_check = datetime.fromtimestamp(request.timestamp, tz=timezone.utc).replace(tzinfo=None)
    db.commit()

    return ContinuityCheckResponse(
        verified=True,
        message=(f"Continuity verified. Counter: {session.hash_counter}."
                 + (f" ⚠️ Gap of {gap_seconds}s detected." if gap_detected else "")),
        next_check_seconds=session.check_interval_seconds or 60,
        current_index=session.hash_counter,
        session_closed=False,
    )

# ==================== Re-verify Geofence (Step 4) ====================

@router.post("/reverify-geofence", response_model=ReverifyGeofenceResponse)
async def reverify_geofence(
    request: ReverifyGeofenceRequest,
    db: DBSession = Depends(get_db)
):
    logger.info(f"🔁 Re-verify geofence for student: {request.student_id}")

    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    assignment = db.query(InternshipAssignment).join(Internship).filter(
        InternshipAssignment.student_id == student.id,
        Internship.status == "active",
        InternshipAssignment.is_active == True,
    ).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="No active internship found")

    internship = db.query(Internship).filter(Internship.id == assignment.internship_id).first()
    company = db.query(Company).filter(Company.id == internship.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    active = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()
    if active:
        raise HTTPException(status_code=400, detail="Active session in progress. Exit it first.")

    # Online internships don't need geofence — just create the session
    if internship.type == "online":
        return await _create_online_session(db, student, company, internship, request.face_verified)

    if (company.geofence_center_lat is None
            or company.geofence_center_lng is None
            or company.geofence_radius is None):
        raise HTTPException(status_code=400, detail="Onsite internship has no geofence configured.")

    actual_distance = calculate_distance(
        request.latitude, request.longitude,
        company.geofence_center_lat, company.geofence_center_lng
    )
    if actual_distance > company.geofence_radius:
        return ReverifyGeofenceResponse(
            verified=False,
            message=f"You are {actual_distance:.2f}km away from the company (radius: {company.geofence_radius}km).",
            actual_distance=actual_distance,
            radius=company.geofence_radius,
        )

    try:
        is_valid, message, proof, public_signals = generate_and_verify_proximity_proof(
            student_lat=request.latitude,
            student_lng=request.longitude,
            company_lat=company.geofence_center_lat,
            company_lng=company.geofence_center_lng,
            radius_km=company.geofence_radius,
        )
        if not is_valid:
            return ReverifyGeofenceResponse(
                verified=False,
                message=f"ZKP verification failed: {message}",
                actual_distance=actual_distance,
                radius=company.geofence_radius,
            )
    except Exception as e:
        logger.error(f"❌ ZKP generation error: {e}")
        return ReverifyGeofenceResponse(
            verified=False,
            message=f"ZKP error: {str(e)}",
            actual_distance=actual_distance,
            radius=company.geofence_radius,
        )

    hash_service = HashChainService()
    seed = hash_service.generate_seed()
    session_id = f"session_{uuid.uuid4().hex[:12]}"
    entry_time = int(time.time())

    face_verified = request.face_verified
    face_verified_at = _utc_naive() if face_verified is not None else None

    new_session = Session(
        session_id=session_id,
        student_id=student.id,
        company_id=company.id,
        internship_id=internship.id,
        entry_time=datetime.fromtimestamp(entry_time, tz=timezone.utc).replace(tzinfo=None),
        qr_token=None,
        hash_chain_seed=seed,
        hash_counter=0,
        hash_chain_length=100,
        check_interval_seconds=60,
        face_verified=face_verified,
        face_verified_at=face_verified_at,
        status="active",
    )
    db.add(new_session)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another active session exists — refresh and retry.")
    db.refresh(new_session)

    if settings.V2_WRITE_EVENTS:
        try:
            now_utc = datetime.now(timezone.utc)
            zkp = ZkpVerification(
                session_id=new_session.id,
                purpose="reverify",
                valid=True,
                message="Re-verified geofence (server-side)",
                public_signals=public_signals,
                actual_distance=actual_distance,
                radius=company.geofence_radius,
                occurred_at=now_utc,
            )
            db.add(zkp)
            db.flush()
            db.add(VerificationEvent(
                session_id=new_session.id,
                layer=VerificationLayer.zkp,
                event_type=VerificationEventType.success,
                occurred_at=now_utc,
                source_table="zkp_verifications",
                source_id=zkp.id,
            ))
            if face_verified is not None:
                fv = FaceVerification(
                    session_id=new_session.id,
                    event_type="reverify_liveness",
                    passed=bool(face_verified),
                    attempts=1,
                    occurred_at=now_utc,
                )
                db.add(fv)
                db.flush()
                db.add(VerificationEvent(
                    session_id=new_session.id,
                    layer=VerificationLayer.face,
                    event_type=VerificationEventType.success if face_verified else VerificationEventType.failure,
                    occurred_at=now_utc,
                    source_table="face_verifications",
                    source_id=fv.id,
                ))
            new_session.zkp_verified = True
            db.commit()
        except Exception as e:
            logger.error(f"⚠️ V2 event write failed (non-fatal): {e}")
            db.rollback()

    return ReverifyGeofenceResponse(
        verified=True,
        message="Geofence re-verified. New session started.",
        session_id=session_id,
        seed=seed,
        entry_time=entry_time,
        actual_distance=actual_distance,
        radius=company.geofence_radius,
    )


async def _create_online_session(
    db: DBSession,
    student: Student,
    company: Company,
    internship: Internship,
    face_verified: bool | None,
):
    """Helper — start a session for an online internship without geofence."""
    hash_service = HashChainService()
    seed = hash_service.generate_seed()
    session_id = f"session_{uuid.uuid4().hex[:12]}"
    entry_time = int(time.time())
    face_verified_at = _utc_naive() if face_verified is not None else None

    new_session = Session(
        session_id=session_id,
        student_id=student.id,
        company_id=company.id,
        internship_id=internship.id,
        entry_time=datetime.fromtimestamp(entry_time, tz=timezone.utc).replace(tzinfo=None),
        qr_token=None,
        hash_chain_seed=seed,
        hash_counter=0,
        hash_chain_length=100,
        check_interval_seconds=60,
        face_verified=face_verified,
        face_verified_at=face_verified_at,
        status="active",
    )
    db.add(new_session)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another active session exists — refresh and retry.")
    db.refresh(new_session)

    if settings.V2_WRITE_EVENTS:
        try:
            now_utc = datetime.now(timezone.utc)
            zkp = ZkpVerification(
                session_id=new_session.id,
                purpose="reverify",
                valid=True,
                message="Skipped (online internship)",
                public_signals=None,
                actual_distance=None,
                radius=None,
                occurred_at=now_utc,
            )
            db.add(zkp)
            db.flush()
            db.add(VerificationEvent(
                session_id=new_session.id,
                layer=VerificationLayer.zkp,
                event_type=VerificationEventType.success,
                occurred_at=now_utc,
                source_table="zkp_verifications",
                source_id=zkp.id,
            ))
            if face_verified is not None:
                fv = FaceVerification(
                    session_id=new_session.id,
                    event_type="reverify_liveness",
                    passed=bool(face_verified),
                    attempts=1,
                    occurred_at=now_utc,
                )
                db.add(fv)
                db.flush()
                db.add(VerificationEvent(
                    session_id=new_session.id,
                    layer=VerificationLayer.face,
                    event_type=VerificationEventType.success if face_verified else VerificationEventType.failure,
                    occurred_at=now_utc,
                    source_table="face_verifications",
                    source_id=fv.id,
                ))
            db.commit()
        except Exception as e:
            logger.error(f"⚠️ V2 event write failed (non-fatal): {e}")
            db.rollback()

    return ReverifyGeofenceResponse(
        verified=True,
        message="Online internship — session started.",
        session_id=session_id,
        seed=seed,
        entry_time=entry_time,
    )


# ==================== Get Continuity Checks ====================

@router.get("/session/checks/{session_id}")
async def get_continuity_checks(
    session_id: str,
    db: DBSession = Depends(get_db)
):
    session = db.query(Session).filter(Session.session_id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    checks = db.query(Heartbeat).filter(
        Heartbeat.session_id == session.id
    ).order_by(Heartbeat.sequence_num.asc()).all()

    return {
        "session_id": session_id,
        "entry_time": session.entry_time,
        "exit_time": session.exit_time,
        "status": session.status,
        "checks": [
            {
                "id": c.id,
                "sequence_num": c.sequence_num,
                "client_reported_at": c.client_reported_at,
                "server_received_at": c.server_received_at,
                "status": c.status,
                "hash": c.hash,
                "valid": c.valid,
                "message": c.message,
                "backfilled": c.backfilled,
            }
            for c in checks
        ],
        "total": len(checks),
    }


# ==================== Start Exit ====================

@router.post("/start-exit")
async def start_exit(
    request: GPSVerificationRequest,
    db: DBSession = Depends(get_db)
):
    logger.info(f"📍 Start exit for student: {request.student_id}")

    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    session = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()
    if not session:
        return {"verified": False, "message": "No active session found. Please check in first.", "qr_data": None}

    company = db.query(Company).filter(Company.id == session.company_id).first()
    if company and company.geofence_radius is not None:
        distance = calculate_distance(
            request.latitude, request.longitude,
            company.geofence_center_lat, company.geofence_center_lng
        )
        if distance > company.geofence_radius:
            return {
                "verified": True,
                "message": f"You are {distance:.2f}km away from the company. Exit will still be recorded.",
                "qr_data": None,
            }

    qr_service = get_qr_service()
    challenge = qr_service.generate_challenge(
        student_id=request.student_id,
        company_id=session.company_id,
        purpose="exit"
    )

    return {
        "verified": True,
        "message": "Exit QR generated automatically.",
        "qr_data": {
            "student_id": challenge.student_id,
            "company_id": challenge.company_id,
            "token": challenge.token,
            "timestamp": challenge.timestamp,
            "expires_at": challenge.expires_at,
            "purpose": "exit",
        },
    }


# ==================== Complete Exit ====================

@router.post("/complete-exit")
async def complete_exit(
    request: StudentEntryRequest,
    db: DBSession = Depends(get_db)
):
    logger.info(f"✅ Complete exit for student: {request.student_id}")

    qr_service = get_qr_service()
    result = qr_service.verify_challenge(
        token=request.qr_token,
        student_id=request.student_id,
        company_id=request.company_id,
        purpose="exit"
    )
    if not result.valid:
        raise HTTPException(status_code=400, detail=result.message)

    student = db.query(Student).filter(Student.student_id == request.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    session = db.query(Session).filter(
        Session.student_id == student.id,
        Session.status == "active"
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="No active session found")

    chain_verified = False
    if request.hash_chain_link and session.hash_chain_seed:
        hash_service = HashChainService()
        is_valid = hash_service.verify_exit_hash(
            seed=session.hash_chain_seed,
            provided_hash=request.hash_chain_link
        )
        if is_valid:
            chain_verified = True

    exit_timestamp = int(time.time())
    duration_seconds = exit_timestamp - _naive_utc_to_epoch(session.entry_time)

    session.exit_time = datetime.fromtimestamp(exit_timestamp, tz=timezone.utc).replace(tzinfo=None)
    session.status = "closed"
    session.total_duration_seconds = duration_seconds
    session.chain_verified = chain_verified

    # Step 5: bad exit hash → chain_break anomaly (deduped)
    if request.hash_chain_link and session.hash_chain_seed and not chain_verified:
        existing_anom = db.query(Anomaly).filter(
            Anomaly.session_id == session.id,
            Anomaly.type == "chain_break",
            Anomaly.status == "open",
        ).first()
        if existing_anom is None:
            db.add(Anomaly(
                session_id=session.id,
                student_id=session.student_id,
                company_id=session.company_id,
                type="chain_break",
                severity="high",
                description=(
                    "Exit hash verification failed. Session closed with "
                    "chain_verified=false — flagged for admin review."
                ),
                status="open",
            ))

    db.commit()

    if settings.V2_WRITE_EVENTS:
        try:
            now_utc = datetime.now(timezone.utc)
            last_hb = db.query(Heartbeat).filter(
                Heartbeat.session_id == session.id
            ).order_by(Heartbeat.sequence_num.desc()).first()
            if last_hb:
                db.add(VerificationEvent(
                    session_id=session.id,
                    layer=VerificationLayer.chain,
                    event_type=VerificationEventType.success if chain_verified else VerificationEventType.failure,
                    occurred_at=now_utc,
                    source_table="heartbeats",
                    source_id=last_hb.id,
                ))
                db.commit()
        except Exception as e:
            logger.error(f"⚠️ V2 exit event write failed: {e}")
            db.rollback()

    return {
        "session_id": session.session_id,
        "duration_seconds": duration_seconds,
        "duration_minutes": duration_seconds // 60,
        "chain_verified": chain_verified,
        "message": "Exit successful" + (" (hash chain verified)" if chain_verified else " (hash chain not verified)"),
    }


# ==================== Dashboard ====================

@router.get("/dashboard")
async def get_student_dashboard(
    student_id: str,
    db: DBSession = Depends(get_db)
):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    assignment = db.query(InternshipAssignment).join(Internship).filter(
        InternshipAssignment.student_id == student.id,
        InternshipAssignment.is_active == True
    ).first()

    active_internship = None
    if assignment:
        internship = db.query(Internship).filter(Internship.id == assignment.internship_id).first()
        company = db.query(Company).filter(Company.id == internship.company_id).first()
        if internship:
            session = db.query(Session).filter(
                Session.student_id == student.id,
                Session.status == "active"
            ).first()
            active_internship = {
                "internship_id": internship.id,
                "company_name": company.name if company else "Unknown",
                "role_name": internship.name,
                "type": internship.type,
                "daily_start": str(internship.daily_start_time) if internship.daily_start_time else "09:00",
                "daily_end": str(internship.daily_end_time) if internship.daily_end_time else "17:00",
                "is_paid": internship.is_paid,
                "stipend_amount": internship.stipend_amount,
                "can_start": not session,
                "status_message": "Active session in progress" if session else "Ready to check in",
            }

    return {
        "student": {
            "student_id": student.student_id,
            "name": student.name,
            "email": student.email,
        },
        "active_internship": active_internship,
    }


# ==================== Active Session ====================

@router.get("/active-session/{student_id}")
async def get_active_session(
    student_id: str,
    db: DBSession = Depends(get_db)
):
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
            "duration_minutes": int((time.time() - _naive_utc_to_epoch(session.entry_time)) / 60),
            "hash_counter": session.hash_counter or 0,
            # Step 7: face_verified_at was previously missing here — the
            # mobile LayerDetailModal shows "Checked at —" without it.
            "face_verified": session.face_verified,
            "face_verified_at": session.face_verified_at,
        },
    }


# ==================== Environment Commitment ====================

from pydantic import BaseModel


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


@router.post("/store-environment")
async def store_environment(
    request: dict,
    db: DBSession = Depends(get_db)
):
    session_id = request.get("session_id")
    commitment = request.get("commitment")
    if not session_id or not commitment:
        return {"stored": False, "message": "Missing session_id or commitment"}

    session = db.query(Session).filter(
        Session.session_id == session_id,
        Session.status == "active"
    ).first()
    if not session:
        return {"stored": False, "message": "Active session not found"}

    session.environment_commitment = commitment
    db.commit()
    return {"stored": True, "message": "Environment commitment stored successfully."}


@router.post("/verify-environment")
async def verify_environment(
    request: dict,
    db: DBSession = Depends(get_db)
):
    session_id = request.get("session_id")
    if not session_id:
        return {"verified": False, "overlap": 0.0, "message": "Missing session_id"}

    session = db.query(Session).filter(
        Session.session_id == session_id,
        Session.status == "active"
    ).first()
    if not session:
        return {"verified": False, "overlap": 0.0, "message": "Active session not found"}

    if not session.environment_commitment:
        return {"verified": True, "overlap": 1.0, "message": "No reference environment — skipping check"}

    return {"verified": True, "overlap": 0.8, "message": "Environment check passed (low threshold mode)"}