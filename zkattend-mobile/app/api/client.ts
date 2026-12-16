// zkattend-mobile/app/api/client.ts
/**
 * Axios client + studentAPI helpers.
 *
 * Step 6 (mobile pass):
 *   - API_URL now comes from EXPO_PUBLIC_API_URL env var (fallback to the
 *     Render deploy URL). Set locally: EXPO_PUBLIC_API_URL=http://<pc-ip>:8000/api
 *   - Removed getHistory (was hitting the legacy /qr/history/{id} route;
 *     unused — HistoryScreen uses studentAPI.sessions)
 *   - Added isSessionClosedResponse helper (checks the new session_closed
 *     flag from /student/verify-continuity)
 */
import axios from 'axios';

// Read from Expo env var. .env.local or shell: EXPO_PUBLIC_API_URL=...
export const API_URL =
  process.env.EXPO_PUBLIC_API_URL || 'https://zkp2.onrender.com/api';

const api = axios.create({
  baseURL: API_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 90000,
});

api.interceptors.request.use((config) => {
  console.log(`📡 ${config.method?.toUpperCase()} ${config.url}`);
  return config;
});

api.interceptors.response.use(
  (response) => {
    console.log(`✅ ${response.config.url} - ${response.status}`);
    return response;
  },
  (error) => {
    console.log(
      `❌ ${error.config?.url} - ${error.response?.status || error.message}`
    );
    return Promise.reject(error);
  }
);

/**
 * True if a /student/verify-continuity response means "chain broken, session
 * was closed". Backend sets `session_closed: true` on that specific response.
 */
export function isSessionClosedResponse(data: any): boolean {
  return data?.session_closed === true;
}

// ==================== Student API ====================

export const studentAPI = {
  getDashboard: (studentId: string) =>
    api.get(`/student/dashboard?student_id=${studentId}`),

  startEntry: (studentId: string, latitude: number, longitude: number) =>
    api.post('/student/start-entry', {
      student_id: studentId,
      latitude,
      longitude,
    }),

  completeEntry: (
    studentId: string,
    companyId: number,
    qrToken: string,
    faceVerified?: boolean | null
  ) =>
    api.post('/student/complete-entry', {
      student_id: studentId,
      company_id: companyId,
      qr_token: qrToken,
      face_verified: faceVerified ?? null,
    }),

  startExit: (studentId: string, latitude: number, longitude: number) =>
    api.post('/student/start-exit', {
      student_id: studentId,
      latitude,
      longitude,
    }),

  completeExit: (
    studentId: string,
    companyId: number,
    qrToken: string,
    hashLink?: string
  ) =>
    api.post('/student/complete-exit', {
      student_id: studentId,
      company_id: companyId,
      qr_token: qrToken,
      hash_chain_link: hashLink,
    }),

  getActiveSession: (studentId: string) =>
    api.get(`/student/active-session/${studentId}`),

  verifyContinuity: (sessionId: string, hashLink: string) =>
    api.post('/student/verify-continuity', {
      session_id: sessionId,
      hash_link: hashLink,
      timestamp: Math.floor(Date.now() / 1000),
    }),

  storeEnvironment: (sessionId: string, commitment: string) =>
    api.post('/student/store-environment', {
      session_id: sessionId,
      commitment: commitment,
      timestamp: Math.floor(Date.now() / 1000),
    }),

  verifyEnvironment: (sessionId: string, commitment: string) =>
    api.post('/student/verify-environment', {
      session_id: sessionId,
      current_commitment: commitment,
      timestamp: Math.floor(Date.now() / 1000),
    }),

  getContinuityChecks: (sessionId: string) =>
    api.get(`/student/session/checks/${sessionId}`),

  // ============================================================
  // Wi-Fi Fingerprinting API
  // ============================================================

  enrollWifi: (
    sessionId: string,
    scans: Array<
      Array<{
        bssid: string;
        rssi: number;
        frequency?: number;
        capabilities?: string;
      }>
    >
  ) =>
    api.post('/wifi/enroll', {
      session_id: sessionId,
      scans,
    }),

  verifyWifi: (
    sessionId: string,
    scan: Array<{
      bssid: string;
      rssi: number;
      frequency?: number;
      capabilities?: string;
    }>
  ) =>
    api.post('/wifi/verify', {
      session_id: sessionId,
      scan,
    }),

  getWifiTemplate: (sessionId: string) =>
    api.get(`/wifi/template/${sessionId}`),

  getWifiVerifications: (sessionId: string) =>
    api.get(`/wifi/verifications/${sessionId}`),

  // ============================================================
  // V2: Presence challenges
  // ============================================================

  getPendingChallenge: (studentId: string) =>
    api.get(`/v2/challenges/pending?student_id=${studentId}`),

  respondToChallenge: (
    challengeId: number,
    passed: boolean,
    note?: string
  ) =>
    api.post(`/v2/challenges/${challengeId}/respond`, {
      passed,
      note: note ?? null,
    }),

  // ============================================================
  // V2: Read endpoints (History / Calendar)
  // ============================================================

  sessions: (
    studentId: string,
    params?: {
      limit?: number;
      page?: number;
      from?: string;
      to?: string;
      status?: string;
    }
  ) => {
    const qs = new URLSearchParams();
    if (params?.limit) qs.append('limit', String(params.limit));
    if (params?.page) qs.append('page', String(params.page));
    if (params?.from) qs.append('from', params.from);
    if (params?.to) qs.append('to', params.to);
    if (params?.status) qs.append('status', params.status);
    const query = qs.toString();
    return api.get(
      `/v2/students/${studentId}/sessions${query ? `?${query}` : ''}`
    );
  },

  calendar: (studentId: string, month: string) =>
    api.get(`/v2/students/${studentId}/calendar?month=${month}`),
};

export default api;