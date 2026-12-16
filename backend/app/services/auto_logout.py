# backend/app/services/auto_logout.py
"""
Auto-logout sweeper.

Closes active sessions whose internship's daily_end_time has passed,
evaluated in the COMPANY's timezone (per W3).

Rules:
  - Session must be active.
  - Session must have an internship_id linked (to look up daily_end_time).
  - Now (company-local) > today's daily_end_time.
  - Unclosed anomalies are left as-is (per W4) — admin reviews later.

Called from main.py's _challenge_sweeper loop on every tick.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session as DBSession

from ..models import Session, Internship, Company, VerificationEvent, VerificationLayer, VerificationEventType
from ..core.config import settings

logger = logging.getLogger(__name__)


def _utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _company_tz(company: Company | None) -> ZoneInfo:
    tz_name = (getattr(company, "timezone", None) or settings.DEFAULT_COMPANY_TZ or "Asia/Kolkata")
    try:
        return ZoneInfo(tz_name)
    except Exception:
        try:
            return ZoneInfo(settings.DEFAULT_COMPANY_TZ)
        except Exception:
            return ZoneInfo("UTC")


def sweep_auto_logout(db: DBSession) -> int:
    """
    Close active sessions past daily_end_time (company tz).
    Returns count of sessions closed. Caller must commit.
    """
    active_sessions = (
        db.query(Session)
        .filter(Session.status == "active")
        .all()
    )
    if not active_sessions:
        return 0

    closed_count = 0
    now_utc = datetime.now(timezone.utc)

    for sess in active_sessions:
        # Need internship → daily_end_time, and company → timezone
        if not sess.internship_id:
            continue
        internship = db.query(Internship).filter(Internship.id == sess.internship_id).first()
        if internship is None or internship.daily_end_time is None:
            continue

        company = db.query(Company).filter(Company.id == sess.company_id).first()
        tz = _company_tz(company)

        # The date to check: session's entry date in company tz
        if sess.entry_time is None:
            continue
        try:
            entry_utc = sess.entry_time.replace(tzinfo=timezone.utc)
        except Exception:
            continue

        entry_local_date = entry_utc.astimezone(tz).date()
        end_dt_local = datetime.combine(
            entry_local_date,
            internship.daily_end_time,
            tzinfo=tz,
        )
        if now_utc <= end_dt_local.astimezone(timezone.utc):
            continue  # not yet past end-of-day

        # Close it
        now_naive = _utc_naive()
        sess.exit_time = now_naive
        sess.status = "closed"
        # Best-effort duration
        try:
            sess.total_duration_seconds = (
                now_naive - sess.entry_time.replace(tzinfo=timezone.utc)
            ).total_seconds()
        except Exception:
            sess.total_duration_seconds = None

        # Overall verification rollup (all three layers verified=True)
        sess.overall_verified = bool(
            sess.zkp_verified is True
            and sess.wifi_verified is True
            and sess.chain_verified is True
        )

        # Audit event
        try:
            db.add(VerificationEvent(
                session_id=sess.id,
                layer=VerificationLayer.chain,
                event_type=VerificationEventType.success,
                occurred_at=now_utc,
                source_table="sessions",
                source_id=sess.id,
            ))
        except Exception:
            pass

        closed_count += 1
        logger.info(
            f"⏱  Auto-logout: session {sess.session_id} closed "
            f"(daily_end_time={internship.daily_end_time}, tz={tz.key})"
        )

    return closed_count