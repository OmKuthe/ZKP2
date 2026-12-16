# backend/app/zk/proof_generator.py
"""
Generate ZK proximity proofs on the backend using snarkjs.

Proves (in-circuit): the student's position is within `radius_km` of the
company's geofence center — without revealing the student's raw coordinates
to anyone reading the proof. (Note: in this architecture the *server* still
receives raw coordinates to build the witness, so this is "privacy-preserving
geofence" not true zero-knowledge — see security notes.)

Coordinate scaling contract (must match qr_proof.circom):
  - Company lat/lng:   int(round(value * 1e6))
  - Student lat/lng:   int(round(value * 1e6))
  - Radius:            (radius_km / 111.0 * 1e6)^2  ← degrees² scaled by 1e12

Step 2 changes:
  - Radius math fixed: previously `radius_km * radius_km * SCALE * SCALE`
    was dimensionally wrong (km² × 1e12 compared against deg² × 1e12).
    Now converts km → deg first, then squares.
  - Subprocess invocation uses `snarkjs_cmd_prefix()` (see _snarkjs.py)
    instead of hardcoded `['npx', 'snarkjs', ...]` — fixes the Windows
    `[WinError 2]` error caused by npx being a `.ps1`/`.cmd` shim.
"""
import json
import os
import subprocess
import tempfile
from typing import Dict, Any, List, Tuple
import logging

from ._snarkjs import snarkjs_cmd_prefix

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------
# Paths
# ---------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CIRCUIT_DIR = os.path.join(BASE_DIR, 'circuits', 'qr_proof', 'build')
WASM_PATH = os.path.join(CIRCUIT_DIR, 'qr_proof_js', 'qr_proof.wasm')
ZKEY_PATH = os.path.join(CIRCUIT_DIR, 'circuit_final.zkey')

# ---------------------------------------------------------------
# Constants
# ---------------------------------------------------------------
SCALE = 1_000_000               # 6 decimal places for coordinates
DEG_PER_KM = 1.0 / 111.0        # ~1 km ≈ 1/111 of a degree of latitude

logger.info(f"📁 Circuit directory: {CIRCUIT_DIR}")
logger.info(f"📁 WASM path: {WASM_PATH}")
logger.info(f"📁 ZKEY path: {ZKEY_PATH}")
logger.info(f"🔧 snarkjs prefix: {snarkjs_cmd_prefix()}")


def float_to_field(value: float) -> int:
    """Convert a float coordinate to a scaled integer field element."""
    return int(round(value * SCALE))


def generate_proximity_proof(
    student_lat: float,
    student_lng: float,
    company_lat: float,
    company_lng: float,
    radius_km: float
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Generate a Groth16 proximity proof.

    Public signals (returned in order):
        [pub_class_x, pub_class_y, pub_radius_sq]

    Private inputs (never returned):
        priv_student_x, priv_student_y

    Returns (proof, public_signals). Raises RuntimeError on failure.
    """
    try:
        logger.info("🔐 Generating Proximity proof")
        logger.info(f"   Student: ({student_lat}, {student_lng})")
        logger.info(f"   Company: ({company_lat}, {company_lng})")
        logger.info(f"   Radius:  {radius_km} km")

        # -------- Scaled inputs --------
        pub_class_x = float_to_field(company_lat)
        pub_class_y = float_to_field(company_lng)
        priv_student_x = float_to_field(student_lat)
        priv_student_y = float_to_field(student_lng)

        # ⭐ RADIUS MATH — convert km → degrees BEFORE squaring + scaling.
        radius_deg = radius_km * DEG_PER_KM
        pub_radius_sq = int((radius_deg * SCALE) ** 2)

        input_data = {
            "pub_class_x": pub_class_x,
            "pub_class_y": pub_class_y,
            "pub_radius_sq": pub_radius_sq,
            "priv_student_x": priv_student_x,
            "priv_student_y": priv_student_y,
        }

        logger.info("📝 Scaled inputs:")
        logger.info(f"   pub_class_x:    {pub_class_x}")
        logger.info(f"   pub_class_y:    {pub_class_y}")
        logger.info(f"   radius_deg:     {radius_deg:.6f}  (radius_km={radius_km})")
        logger.info(f"   pub_radius_sq:  {pub_radius_sq}")
        logger.info(f"   priv_student_x: {priv_student_x}")
        logger.info(f"   priv_student_y: {priv_student_y}")

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(input_data, f)
            input_path = f.name

        witness_path = tempfile.mktemp(suffix='.wtns')
        proof_path = tempfile.mktemp(suffix='.json')
        pub_path = tempfile.mktemp(suffix='.json')

        prefix = snarkjs_cmd_prefix()

        try:
            logger.info("📝 Generating witness...")
            witness_result = subprocess.run(
                prefix + ['wtns', 'calculate', WASM_PATH, input_path, witness_path],
                capture_output=True,
                text=True,
                timeout=30
            )

            if witness_result.returncode != 0:
                logger.error(f"❌ Witness stdout: {witness_result.stdout}")
                logger.error(f"❌ Witness stderr: {witness_result.stderr}")
                raise RuntimeError(f"Witness generation failed: {witness_result.stderr or witness_result.stdout}")

            logger.info("✅ Witness generated")

            logger.info("🔐 Generating proof...")
            proof_result = subprocess.run(
                prefix + ['groth16', 'prove', ZKEY_PATH, witness_path, proof_path, pub_path],
                capture_output=True,
                text=True,
                timeout=60
            )

            if proof_result.returncode != 0:
                logger.error(f"❌ Proof stderr: {proof_result.stderr}")
                raise RuntimeError(f"Proof generation failed: {proof_result.stderr}")

            logger.info("✅ Proof generated")

            with open(proof_path, 'r') as f:
                proof = json.load(f)

            with open(pub_path, 'r') as f:
                public_signals = json.load(f)

            logger.info(f"   Public signals: {public_signals}")
            logger.info(f"   Proof size: {len(str(proof))} bytes")

            return proof, public_signals

        finally:
            for path in [input_path, witness_path, proof_path, pub_path]:
                try:
                    if os.path.exists(path):
                        os.unlink(path)
                except Exception:
                    pass

    except Exception as e:
        logger.error(f"❌ Proof generation failed: {e}")
        raise


def generate_and_verify_proximity_proof(
    student_lat: float,
    student_lng: float,
    company_lat: float,
    company_lng: float,
    radius_km: float
) -> Tuple[bool, str, Dict[str, Any], List[str]]:
    """
    Generate + verify a proximity proof in one call.

    Returns (is_valid, message, proof, public_signals).
    On failure: (False, error_message, None, None).
    """
    try:
        proof, public_signals = generate_proximity_proof(
            student_lat, student_lng,
            company_lat, company_lng,
            radius_km
        )

        from .verifier import get_verifier
        verifier = get_verifier()
        is_valid, message = verifier.verify_proof(proof, public_signals)

        logger.info(f"📊 Verification result: {is_valid} - {message}")

        return is_valid, message, proof, public_signals

    except Exception as e:
        logger.error(f"❌ Generate and verify failed: {e}")
        return False, str(e), None, None