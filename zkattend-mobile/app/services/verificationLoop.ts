// zkattend-mobile/app/services/verificationLoop.ts
/**
 * Headless verification loop.
 * One call = one full cycle (continuity + Wi-Fi + challenge check).
 * The loop does NOT schedule itself — the caller owns the timer.
 *
 * Step 6 (mobile pass):
 *   - Detects `session_closed: true` from /student/verify-continuity →
 *     emits `onSessionEnded` → stops the loop. Dashboard listens and can
 *     alert the user + stop the foreground service.
 *   - ContinuityResult gains `sessionEnded: boolean` (default false).
 *   - runCycleOnce short-circuits (skips wifi + challenge) when session
 *     just closed — those calls would 404.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';

import { studentAPI, isSessionClosedResponse } from '../api/client';
import { captureEnvironment } from '../native/environment';
import { toAPList } from '../utils/commitment';
import { getCounterHash } from '../utils/hashChain';

// ============================================================
// Public types
// ============================================================

export type CycleReason = 'auto' | 'manual' | 'resume' | 'exit';

export interface ContinuityResult {
  attempted: boolean;
  verified: boolean;
  counter: number;
  message: string;
  error?: string;
  /** NEW: true iff this response means "chain broken, session closed". */
  sessionEnded?: boolean;
}

export interface WifiResult {
  attempted: boolean;
  verified: boolean;
  score: number;
  anomaly: boolean;
  message: string;
  anomalyId?: number | null;
  error?: string;
}

export interface PendingChallengeInfo {
  challengeId: number;
  sessionId: string;
  issuedAt: string;
  expiresAt: string;
  reason?: string;
}

export interface ChallengeResult {
  checked: boolean;
  pending: boolean;
  challenge?: PendingChallengeInfo;
  error?: string;
}

export interface CycleResult {
  reason: CycleReason;
  timestamp: number;
  continuity: ContinuityResult;
  wifi: WifiResult;
  challenge: ChallengeResult;
}

export interface LoopConfig {
  sessionId: string;
  seed: string;
  studentId: string;
}

export interface LoopListeners {
  onContinuityResult?: (result: ContinuityResult) => void;
  onWifiResult?: (result: WifiResult) => void;
  onChallengePending?: (challenge: PendingChallengeInfo) => void;
  onCycleComplete?: (result: CycleResult) => void;
  /** Fired once, when a continuity call returns session_closed: true. */
  onSessionEnded?: (reason: string) => void;
}

// ============================================================
// Internal state
// ============================================================

interface StoredChainData {
  sessionId: string;
  seed: string;
  counter: number;
  studentId: string;
}

let _config: LoopConfig | null = null;
let _listeners: LoopListeners = {};
let _counter = 0;
let _running = false;
let _wifiEnabled = false;

// ============================================================
// Storage helpers
// ============================================================

function chainKey(sessionId: string): string {
  return `chain_${sessionId}`;
}

async function persistCounter(sessionId: string, counter: number): Promise<void> {
  try {
    const key = chainKey(sessionId);
    const existing = await AsyncStorage.getItem(key);
    let data: StoredChainData | null = existing ? JSON.parse(existing) : null;
    if (data) {
      data.counter = counter;
    } else if (_config) {
      data = {
        sessionId: _config.sessionId,
        seed: _config.seed,
        counter,
        studentId: _config.studentId,
      };
    } else {
      return;
    }
    await AsyncStorage.setItem(key, JSON.stringify(data));
  } catch (err) {
    console.error('❌ [verificationLoop] Failed to persist counter:', err);
  }
}

// ============================================================
// Lifecycle
// ============================================================

export function startLoop(config: LoopConfig, listeners: LoopListeners = {}): void {
  _config = { ...config };
  _listeners = listeners;
  _counter = 0;
  _running = false;
  _wifiEnabled = false;
  console.log(
    `🔁 [verificationLoop] Started (session=${config.sessionId}, wifi=${_wifiEnabled})`
  );
}

export function restoreLoop(
  config: LoopConfig,
  restoredCounter: number,
  listeners: LoopListeners = {}
): void {
  _config = { ...config };
  _listeners = listeners;
  _counter = restoredCounter;
  _running = false;
  _wifiEnabled = true;
  console.log(
    `🔁 [verificationLoop] Restored (session=${config.sessionId}, counter=${restoredCounter})`
  );
}

export function stopLoop(): void {
  _config = null;
  _listeners = {};
  _counter = 0;
  _running = false;
  _wifiEnabled = false;
  console.log('🔁 [verificationLoop] Stopped');
}

export function isLoopRunning(): boolean {
  return _config !== null;
}

export function getCurrentCounter(): number {
  return _counter;
}

export function setWifiEnabled(enabled: boolean): void {
  _wifiEnabled = enabled;
  console.log(`🔁 [verificationLoop] wifiEnabled = ${enabled}`);
}

// ============================================================
// Continuity check
// ============================================================

async function runContinuity(): Promise<ContinuityResult> {
  if (!_config) {
    return {
      attempted: false,
      verified: false,
      counter: 0,
      message: 'Loop not started',
      error: 'not_started',
    };
  }

  const nextCounter = _counter + 1;
  try {
    const hash = await getCounterHash(_config.seed, nextCounter);
    const response = await studentAPI.verifyContinuity(_config.sessionId, hash);
    const data = response.data as {
      verified: boolean;
      message: string;
      current_index: number;
      session_closed?: boolean;
    };

    // ── Chain break: session ended ──
    if (isSessionClosedResponse(data)) {
      console.warn(
        `🔴 [verificationLoop] Session ended by chain break (was counter ${_config ? _counter : '?'})`
      );
      const result: ContinuityResult = {
        attempted: true,
        verified: false,
        counter: nextCounter,
        message: `⛔ Chain broken — session ended`,
        sessionEnded: true,
      };
      _listeners.onContinuityResult?.(result);
      _listeners.onSessionEnded?.(data.message || 'chain_break');

      // Stop the loop — no further API calls to the closed session
      stopLoop();
      return result;
    }

    // ── Normal verified ──
    if (data.verified) {
      _counter = nextCounter;
      await persistCounter(_config.sessionId, nextCounter);
      const result: ContinuityResult = {
        attempted: true,
        verified: true,
        counter: nextCounter,
        message: `✅ Continuity #${nextCounter} verified`,
      };
      _listeners.onContinuityResult?.(result);
      return result;
    }

    // ── Failed but session still active ──
    const result: ContinuityResult = {
      attempted: true,
      verified: false,
      counter: nextCounter,
      message: `❌ Continuity #${nextCounter} failed: ${data.message}`,
    };
    _listeners.onContinuityResult?.(result);
    return result;
  } catch (err: any) {
    const result: ContinuityResult = {
      attempted: true,
      verified: false,
      counter: nextCounter,
      message: `❌ Continuity #${nextCounter} network error`,
      error: err?.message || String(err),
    };
    _listeners.onContinuityResult?.(result);
    return result;
  }
}

// ============================================================
// Wi-Fi check
// ============================================================

async function runWifi(): Promise<WifiResult> {
  if (!_config || !_wifiEnabled) {
    return {
      attempted: false,
      verified: false,
      score: 0,
      anomaly: false,
      message: _config ? 'Wi-Fi disabled' : 'Loop not started',
    };
  }

  try {
    const envData = await captureEnvironment();
    if (envData.aps.length === 0) {
      const result: WifiResult = {
        attempted: true,
        verified: false,
        score: 0,
        anomaly: false,
        message: '⚠️ No APs seen — skipping',
      };
      _listeners.onWifiResult?.(result);
      return result;
    }

    const aps = toAPList(envData.aps);
    const response = await studentAPI.verifyWifi(_config.sessionId, aps);
    const data = response.data as {
      verified: boolean;
      similarity_score: number;
      is_anomaly: boolean;
      message: string;
      anomaly_id?: number | null;
    };

    const result: WifiResult = {
      attempted: true,
      verified: data.verified,
      score: data.similarity_score,
      anomaly: data.is_anomaly,
      message: data.verified
        ? `📶 Wi-Fi verified (score ${data.similarity_score.toFixed(2)})`
        : `📶 Wi-Fi anomaly (score ${data.similarity_score.toFixed(2)})`,
      anomalyId: data.anomaly_id ?? null,
    };
    _listeners.onWifiResult?.(result);
    return result;
  } catch (err: any) {
    const result: WifiResult = {
      attempted: true,
      verified: false,
      score: 0,
      anomaly: false,
      message: '❌ Wi-Fi check network error',
      error: err?.message || String(err),
    };
    _listeners.onWifiResult?.(result);
    return result;
  }
}

// ============================================================
// Challenge check
// ============================================================

async function runChallengeCheck(): Promise<ChallengeResult> {
  if (!_config) {
    return { checked: false, pending: false, error: 'not_started' };
  }

  try {
    const response = await studentAPI.getPendingChallenge(_config.studentId);
    const data = response.data as {
      pending: boolean;
      challenge_id?: number;
      session_id?: string;
      issued_at?: string;
      expires_at?: string;
      reason?: string;
    };

    if (!data.pending || !data.challenge_id) {
      return { checked: true, pending: false };
    }

    const challenge: PendingChallengeInfo = {
      challengeId: data.challenge_id,
      sessionId: data.session_id || _config.sessionId,
      issuedAt: data.issued_at || new Date().toISOString(),
      expiresAt: data.expires_at || new Date(Date.now() + 5 * 60_000).toISOString(),
      reason: data.reason,
    };

    console.log(
      `🎯 [verificationLoop] Pending challenge #${challenge.challengeId} (expires ${challenge.expiresAt})`
    );
    _listeners.onChallengePending?.(challenge);

    return { checked: true, pending: true, challenge };
  } catch (err: any) {
    console.log(
      `⚠️ [verificationLoop] Challenge check failed: ${err?.message || err}`
    );
    return {
      checked: true,
      pending: false,
      error: err?.message || String(err),
    };
  }
}

// ============================================================
// One full cycle
// ============================================================

export async function runCycleOnce(
  reason: CycleReason = 'auto'
): Promise<CycleResult> {
  const timestamp = Date.now();

  if (!_config) {
    const noop = {
      attempted: false,
      verified: false,
      message: 'Loop not started',
      error: 'not_started',
    };
    return {
      reason,
      timestamp,
      continuity: { ...noop, counter: 0 },
      wifi: { ...noop, score: 0, anomaly: false },
      challenge: { checked: false, pending: false, error: 'not_started' },
    };
  }

  if (_running) {
    console.log('🔁 [verificationLoop] Cycle already running, skipping');
    return {
      reason,
      timestamp,
      continuity: {
        attempted: false,
        verified: false,
        counter: _counter,
        message: 'Cycle already running',
      },
      wifi: {
        attempted: false,
        verified: false,
        score: 0,
        anomaly: false,
        message: 'Cycle already running',
      },
      challenge: { checked: false, pending: false, error: 'already_running' },
    };
  }

  _running = true;
  console.log(`🔁 [verificationLoop] Cycle start (${reason})`);

  try {
    // Continuity first — if it ends the session, skip the rest (they'd 404).
    const continuity = await runContinuity();

    if (continuity.sessionEnded) {
      const noopWifi: WifiResult = {
        attempted: false,
        verified: false,
        score: 0,
        anomaly: false,
        message: 'Skipped — session ended',
      };
      const noopChallenge: ChallengeResult = {
        checked: false,
        pending: false,
        error: 'session_ended',
      };
      const result: CycleResult = {
        reason,
        timestamp,
        continuity,
        wifi: noopWifi,
        challenge: noopChallenge,
      };
      _listeners.onCycleComplete?.(result);
      return result;
    }

    // Otherwise run the other two in parallel
    const [wifi, challenge] = await Promise.all([
      runWifi(),
      runChallengeCheck(),
    ]);

    const result: CycleResult = { reason, timestamp, continuity, wifi, challenge };
    _listeners.onCycleComplete?.(result);
    return result;
  } finally {
    _running = false;
  }
}