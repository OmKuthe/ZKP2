// app/utils/constants.ts
/**
 * App constants.
 *
 * Step 6 (mobile pass): removed API_ENDPOINTS + STORAGE_KEYS — both
 * unused. API paths live in api/client.ts as template strings;
 * studentId lives in StudentContext (in-memory, not AsyncStorage).
 */
export const APP_NAME = 'ZKAttend';
export const APP_VERSION = '1.0.0';

// ============================================================
// Wi-Fi Fingerprinting config
// ============================================================
export const WIFI_CONFIG = {
  /** How many scan rounds to take during enrollment */
  ENROLL_SCAN_ROUNDS: 3,
  /** Delay between enrollment scans (ms) */
  ENROLL_SCAN_INTERVAL_MS: 5000,
  /** Minimum unique APs for a valid template */
  MIN_APS_FOR_TEMPLATE: 6,
  /** How often to run a Wi-Fi check during an active session (ms) */
  VERIFY_INTERVAL_MS: 60_000, // 1 minute
} as const;