pragma circom 2.1.9;

// Import the comparator from circomlib
include "circomlib/circuits/comparators.circom";

// QRProof — proximity ZK proof.
//
// Proves: (priv_student_x - pub_class_x)^2 + (priv_student_y - pub_class_y)^2 <= pub_radius_sq
//
// Public inputs (declared via component main below):
//   pub_class_x    — company latitude  * 1e6
//   pub_class_y    — company longitude * 1e6
//   pub_radius_sq  — (radius_deg * 1e6)^2  (see proof_generator.py)
//
// Private inputs (never sent to the verifier):
//   priv_student_x — student latitude  * 1e6
//   priv_student_y — student longitude * 1e6
//
// The === on lessEq.out enforces the comparison result is 1 (true).
// If the distance exceeds the radius, no valid proof can be constructed.
template QRProof() {
    // Public inputs
    signal input pub_class_x;
    signal input pub_class_y;
    signal input pub_radius_sq;

    // Private inputs
    signal input priv_student_x;
    signal input priv_student_y;

    // Differences
    signal dx;
    signal dy;
    dx <== priv_student_x - pub_class_x;
    dy <== priv_student_y - pub_class_y;

    // Squared differences
    signal dx_sq;
    signal dy_sq;
    dx_sq <== dx * dx;
    dy_sq <== dy * dy;

    // Squared Euclidean distance (no sqrt needed in-circuit)
    signal dist_sq;
    dist_sq <== dx_sq + dy_sq;

    // Compare dist_sq <= pub_radius_sq
    // 64-bit precision covers our scaled coordinates (values up to ~1e14 for coords^2)
    component lessEq = LessEqThan(64);
    lessEq.in[0] <== dist_sq;
    lessEq.in[1] <== pub_radius_sq;

    // Must be 1 (within radius)
    lessEq.out === 1;
}

// ⭐ THE FIX: declare which inputs are public.
// Without `{public [...]}`, circom treats ALL inputs as private and
// generates a verification key with nPublic = 0 (verification would
// always fail when public signals are supplied).
component main {public [pub_class_x, pub_class_y, pub_radius_sq]} = QRProof();