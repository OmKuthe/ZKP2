# backend/app/models/__init__.py
"""
Canonical model exports. Import all models here so `Base.metadata`
sees them before `create_all` runs.
"""
from .base import Base, TimestampMixin, SoftDeleteMixin
from .company import Company
from .student import Student
from .user import User, UserRole, StudentProfile
from .session import Session, SessionStatus
from .heartbeat import Heartbeat
from .anomaly import Anomaly, AnomalyType, AnomalyStatus, AnomalySeverity
from .internship import Internship, InternshipAssignment
from .wifi import WiFiTemplate, WiFiVerification
from .device import Device
from .verification import (
    ZkpVerification,
    FaceVerification,
    VerificationEvent,
    VerificationLayer,
    VerificationEventType,
)
from .challenge import PresenceChallenge, ChallengeStatus
from .audit import AuditLog, SchemaMigration

__all__ = [
    "Base", "TimestampMixin", "SoftDeleteMixin",
    "Company", "Student",
    "User", "UserRole", "StudentProfile",
    "Session", "SessionStatus",
    "Heartbeat",
    "Anomaly", "AnomalyType", "AnomalyStatus", "AnomalySeverity",
    "Internship", "InternshipAssignment",
    "WiFiTemplate", "WiFiVerification",
    "Device",
    "ZkpVerification", "FaceVerification", "VerificationEvent",
    "VerificationLayer", "VerificationEventType",
    "PresenceChallenge", "ChallengeStatus",
    "AuditLog", "SchemaMigration",
]