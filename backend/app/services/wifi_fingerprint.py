# backend/app/services/wifi_fingerprint.py
"""
Wi-Fi Fingerprinting Service
Implements the Jaccard Similarity with RSSI (JSR) algorithm.

Reference:
    Jakubeit, Peter, Andreas Peter, and Maarten van Steen.
    "The Measurable Environment as Nonintrusive Authentication Factor
    on the Example of WiFi Beacon Frames."
    University of Twente.

Step 5 changes:
  - `_apr_key` now hashes the raw BSSID (SHA-256, hex) before using it as
    the AP identity. Honors the "non-PII" privacy claim — the stored
    template_data contains only hashed BSSID values, not raw MACs.
  - No migration needed: existing raw-BSSID templates are discarded by
    the Step 5 DB reset. From this commit forward, all templates and
    verifications go through `_apr_key` → hashed on both sides.
"""
import hashlib
import json
import logging
from typing import List, Dict, Tuple, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


# ============================================================
# Constants
# ============================================================

RSSI_MIN = -100.0
RSSI_MAX = -30.0

DEFAULT_THRESHOLD = 0.7
DEFAULT_RSSI_TOLERANCE = 0.1
MIN_APS_FOR_VALID_TEMPLATE = 6

MAX_TEMPLATE_APS = 50


# ============================================================
# Helpers
# ============================================================

def normalize_rssi(rssi: float) -> float:
    """Normalize RSSI (dBm) to [0, 1]: -30 → 1.0, -100 → 0.0."""
    if rssi is None:
        return 0.0
    normalized = (rssi - RSSI_MIN) / (RSSI_MAX - RSSI_MIN)
    return max(0.0, min(1.0, normalized))


def _apr_key(ap: Dict) -> str:
    """
    The identity of an AP — SHA-256 hex digest of the raw BSSID.

    Raw BSSID (MAC address) is a hardware identifier (PII in some
    jurisdictions). We hash before storage / matching so the JSON
    blobs in the DB never contain raw MAC addresses.

    Hashing is deterministic: same BSSID → same key, on both the
    template side and the incoming-scan side. So matching works.
    """
    raw = (ap.get("bssid") or "").strip().upper()
    if not raw:
        return ""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _apr_features(ap: Dict) -> str:
    """Capability features of an AP (used together with RSSI to match)."""
    return (ap.get("capabilities") or "").strip()


# ============================================================
# Template creation
# ============================================================

def create_template(
    scans: List[List[Dict]],
    rssi_tolerance: float = DEFAULT_RSSI_TOLERANCE,
    min_aps: int = MIN_APS_FOR_VALID_TEMPLATE,
) -> Dict:
    """
    Build a Wi-Fi fingerprint template from multiple scans.

    Returns a dict with:
      aps — list of consolidated APRs (BSSID is hashed)
      threshold, rssi_tolerance, is_valid, ap_count, message
    """
    if not scans:
        return {
            "aps": [],
            "threshold": DEFAULT_THRESHOLD,
            "rssi_tolerance": rssi_tolerance,
            "is_valid": False,
            "ap_count": 0,
            "message": "No scans provided",
        }

    aggregate: Dict[str, Dict] = {}

    for scan in scans:
        for ap in scan:
            key = _apr_key(ap)
            if not key:
                continue

            if key not in aggregate:
                aggregate[key] = {
                    "rssi_values": [],
                    "capabilities": set(),
                    "frequencies": set(),
                    "seen_count": 0,
                }

            entry = aggregate[key]
            rssi = ap.get("rssi")
            if rssi is not None:
                entry["rssi_values"].append(float(rssi))

            caps = ap.get("capabilities")
            if caps:
                entry["capabilities"].add(caps.strip())

            freq = ap.get("frequency")
            if freq:
                entry["frequencies"].add(int(freq))

            entry["seen_count"] += 1

    consolidated: List[Dict] = []

    for bssid_hash, data in aggregate.items():
        rssi_values = data["rssi_values"]
        if not rssi_values:
            continue

        rssi_values_sorted = sorted(rssi_values)
        median_idx = len(rssi_values_sorted) // 2
        median_rssi = rssi_values_sorted[median_idx]

        capabilities = sorted(data["capabilities"])[0] if data["capabilities"] else ""
        frequency = sorted(data["frequencies"])[0] if data["frequencies"] else None

        consolidated.append({
            "bssid_hash": bssid_hash,     # NOTE: field name changed from 'bssid'
            "rssi": median_rssi,
            "rssi_normalized": normalize_rssi(median_rssi),
            "capabilities": capabilities,
            "frequency": frequency,
            "seen_count": data["seen_count"],
        })

    consolidated.sort(key=lambda a: a["rssi"], reverse=True)
    consolidated = consolidated[:MAX_TEMPLATE_APS]

    ap_count = len(consolidated)
    is_valid = ap_count >= min_aps
    threshold = DEFAULT_THRESHOLD

    message = (
        f"Template created with {ap_count} APs. "
        f"{'Valid' if is_valid else f'INVALID — need at least {min_aps} APs'}."
    )
    logger.info(f"📶 Template: {message}")

    return {
        "aps": consolidated,
        "threshold": threshold,
        "rssi_tolerance": rssi_tolerance,
        "is_valid": is_valid,
        "ap_count": ap_count,
        "message": message,
    }


# ============================================================
# JSR algorithm
# ============================================================

def calculate_jsr(
    template_aps: List[Dict],
    current_aps: List[Dict],
    rssi_tolerance: float = DEFAULT_RSSI_TOLERANCE,
) -> Dict:
    """
    JSR = |Intersection| / |Union|

    - Intersection: APs in both, with matching capabilities AND
      normalized RSSI difference <= tolerance.
    - Union: all unique APs from either side.

    Both sides use hashed BSSIDs via _apr_key.
    """
    if not template_aps or not current_aps:
        return {
            "jsr_score": 0.0,
            "common_aps": 0,
            "total_aps": max(len(template_aps), len(current_aps)),
            "matched_details": [],
            "message": "Empty template or fingerprint",
        }

    # Template entries from create_template already carry bssid_hash —
    # but stored templates may have been created with older field name.
    # Accept both shapes when reading.
    def _key_of(ap: Dict) -> str:
        return ap.get("bssid_hash") or ap.get("bssid") or ""

    template_index = {_key_of(ap): ap for ap in template_aps if _key_of(ap)}
    # Current APs may carry raw 'bssid' — hash them on read
    current_index: Dict[str, Dict] = {}
    for ap in current_aps:
        k = _apr_key(ap) or _key_of(ap)
        if k:
            current_index[k] = ap

    intersection: List[str] = []
    matched_details: List[Dict] = []

    for bssid_hash, t_ap in template_index.items():
        c_ap = current_index.get(bssid_hash)
        if not c_ap:
            continue

        t_caps = _apr_features(t_ap)
        c_caps = _apr_features(c_ap)
        if t_caps and c_caps and t_caps != c_caps:
            continue

        t_rssi_norm = t_ap.get("rssi_normalized")
        if t_rssi_norm is None:
            t_rssi_norm = normalize_rssi(t_ap.get("rssi", RSSI_MIN))
        c_rssi_norm = c_ap.get("rssi_normalized")
        if c_rssi_norm is None:
            c_rssi_norm = normalize_rssi(c_ap.get("rssi", RSSI_MIN))

        rssi_diff = abs(t_rssi_norm - c_rssi_norm)
        if rssi_diff <= rssi_tolerance:
            intersection.append(bssid_hash)
            matched_details.append({
                "bssid_hash": bssid_hash[:16] + "…",  # short for logs
                "template_rssi": t_ap.get("rssi"),
                "current_rssi": c_ap.get("rssi"),
                "rssi_diff": round(rssi_diff, 4),
            })

    union_count = len(set(template_index.keys()) | set(current_index.keys()))
    jsr_score = len(intersection) / union_count if union_count else 0.0

    return {
        "jsr_score": round(jsr_score, 4),
        "common_aps": len(intersection),
        "total_aps": union_count,
        "matched_details": matched_details,
        "message": f"{len(intersection)} APs match out of {union_count} total",
    }


# ============================================================
# High-level verify
# ============================================================

def verify_fingerprint(template: Dict, current_aps: List[Dict]) -> Dict:
    """Verify current scan against a template."""
    template_aps = template.get("aps", [])
    threshold = template.get("threshold", DEFAULT_THRESHOLD)
    rssi_tolerance = template.get("rssi_tolerance", DEFAULT_RSSI_TOLERANCE)

    if not template.get("is_valid", True):
        return {
            "verified": True,
            "is_anomaly": False,
            "jsr_score": 0.0,
            "threshold": threshold,
            "common_aps": 0,
            "total_aps": 0,
            "message": "Template is invalid — skipping Wi-Fi check",
        }

    jsr_result = calculate_jsr(template_aps, current_aps, rssi_tolerance)
    jsr_score = jsr_result["jsr_score"]
    is_match = jsr_score >= threshold
    is_anomaly = not is_match

    message = (
        f"Wi-Fi matches template (score {jsr_score:.2f} ≥ {threshold:.2f})"
        if is_match
        else f"Wi-Fi deviates from template (score {jsr_score:.2f} < {threshold:.2f})"
    )

    return {
        "verified": is_match,
        "is_anomaly": is_anomaly,
        "jsr_score": jsr_score,
        "threshold": threshold,
        "common_aps": jsr_result["common_aps"],
        "total_aps": jsr_result["total_aps"],
        "message": message,
        "matched_details": jsr_result["matched_details"],
    }


# ============================================================
# Serialization helpers
# ============================================================

def template_to_json(template: Dict) -> str:
    return json.dumps(template, default=str)


def template_from_json(json_str: str) -> Dict:
    if not json_str:
        return {}
    try:
        return json.loads(json_str)
    except Exception as e:
        logger.error(f"Failed to parse template JSON: {e}")
        return {}


def fingerprint_to_json(aps: List[Dict]) -> str:
    """Serialize current APRs — hash BSSID before storing (privacy)."""
    hashed = []
    for ap in aps:
        h = dict(ap)
        raw_bssid = h.pop("bssid", None)
        if raw_bssid:
            h["bssid_hash"] = _apr_key({"bssid": raw_bssid})
        hashed.append(h)
    return json.dumps(hashed, default=str)


def fingerprint_from_json(json_str: str) -> List[Dict]:
    if not json_str:
        return []
    try:
        return json.loads(json_str)
    except Exception as e:
        logger.error(f"Failed to parse fingerprint JSON: {e}")
        return []