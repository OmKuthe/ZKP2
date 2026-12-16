# backend/app/services/__init__.py
"""
Services package exports.

Step 3 (B1 + S8): removed PushScheduler — push_scheduler.py was deleted
during the V2→unified cleanup; the challenge/notification path lives in
services/challenges.py + services/push.py now.
"""
from .qr_service import QRService, QRChallenge, QRVerificationResult
from .hash_chain import HashChainService
from .wifi_fingerprint import (
    create_template,
    calculate_jsr,
    verify_fingerprint,
    template_to_json,
    template_from_json,
    fingerprint_to_json,
    fingerprint_from_json,
    normalize_rssi,
    DEFAULT_THRESHOLD,
    DEFAULT_RSSI_TOLERANCE,
    MIN_APS_FOR_VALID_TEMPLATE,
)

__all__ = [
    'QRService',
    'QRChallenge',
    'QRVerificationResult',
    'HashChainService',
    # Wi-Fi Fingerprinting
    'create_template',
    'calculate_jsr',
    'verify_fingerprint',
    'template_to_json',
    'template_from_json',
    'fingerprint_to_json',
    'fingerprint_from_json',
    'normalize_rssi',
    'DEFAULT_THRESHOLD',
    'DEFAULT_RSSI_TOLERANCE',
    'MIN_APS_FOR_VALID_TEMPLATE',
]