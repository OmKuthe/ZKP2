# backend/app/schemas/read.py
"""
Read-side response schemas.

Consumed by app/api/routes/read.py (formerly v2_read.py).

Field names must match the keyword arguments passed by read.py — do not
rename without updating both sides.

All models use from_attributes=True (Pydantic v2) so they can be built
from ORM rows as well as from dicts.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional, List, Dict

from pydantic import BaseModel, ConfigDict


# ---------------------------------------------------------------------------
# Session list (History tab)
# ---------------------------------------------------------------------------

class SessionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: str
    internship_id: Optional[int] = None
    company_name: Optional[str] = None
    internship_name: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_minutes: int = 0
    status: str
    zkp_verified: Optional[bool] = None
    face_verified: Optional[bool] = None
    wifi_verified: Optional[bool] = None
    chain_verified: Optional[bool] = None
    overall_verified: Optional[bool] = None
    anomaly_count: int = 0


class SessionListResponse(BaseModel):
    sessions: List[SessionListItem]
    total: int
    page: int
    limit: int


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------

class CalendarDay(BaseModel):
    day: date
    present: bool
    session_count: int = 0
    verified_count: int = 0
    flagged_count: int = 0


class CalendarResponse(BaseModel):
    student_id: str
    month: str          # "YYYY-MM"
    timezone: str
    days: List[CalendarDay]


# ---------------------------------------------------------------------------
# Session detail (admin drawer)
# ---------------------------------------------------------------------------

class VerificationEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    layer: str
    event_type: str
    occurred_at: datetime
    source_table: str
    source_id: int


class HeartbeatItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sequence_num: int
    valid: bool
    client_reported_at: Optional[datetime] = None
    server_received_at: Optional[datetime] = None
    backfilled: bool = False


class AnomalyItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    severity: str
    status: str
    description: Optional[str] = None
    detected_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    reviewed_by: Optional[int] = None
    review_note: Optional[str] = None


class ChallengeItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    status: str
    issued_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    responded_at: Optional[datetime] = None


class SessionDetail(BaseModel):
    session: SessionListItem
    events: List[VerificationEventItem] = []
    heartbeats: List[HeartbeatItem] = []
    anomalies: List[AnomalyItem] = []
    challenges: List[ChallengeItem] = []


# ---------------------------------------------------------------------------
# Flagged Sessions (admin list)
# ---------------------------------------------------------------------------

class AnomalyRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    session_uuid: Optional[str] = None
    student_name: Optional[str] = None
    student_code: Optional[str] = None
    company_name: Optional[str] = None
    type: str
    severity: str
    status: str
    description: Optional[str] = None
    detected_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None


class AnomalyListResponse(BaseModel):
    anomalies: List[AnomalyRow]
    total: int


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

class LayerSuccessRate(BaseModel):
    layer: str
    attempts: int
    successes: int
    failures: int
    success_rate: float


class AnalyticsSummary(BaseModel):
    from_date: date
    to_date: date
    total_sessions: int
    verified_sessions: int
    flagged_sessions: int
    attendance_rate: float
    anomaly_count_by_severity: Dict[str, int] = {}
    anomaly_count_by_type: Dict[str, int] = {}
    layer_success_rates: List[LayerSuccessRate] = []