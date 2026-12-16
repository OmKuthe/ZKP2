// frontend-web/src/utils/datetime.js
/**
 * UTC datetime helpers.
 *
 * Why this file exists:
 *   The backend (FastAPI + SQLite DateTime) serializes naive UTC strings
 *   like "2026-12-16T04:50:31" — no "Z", no "+00:00". `new Date(str)`
 *   in JavaScript treats such strings as **local time**, which shifts them
 *   by the browser's UTC offset (e.g. +5:30 for IST → shows 10:20 AM when
 *   the moment was 4:50 AM UTC).
 *
 *   parseUtc() appends "Z" if the string has no timezone marker, so the
 *   Date is correctly interpreted as UTC. Call `.toLocaleTimeString()` /
 *   `.toLocaleDateString()` on the result to render in the user's local
 *   timezone.
 *
 *   If the string already has a tz marker ("Z" or "+HH:MM" / "-HH:MM"),
 *   it's used as-is.
 */

/**
 * Parse a backend-sent datetime string as UTC.
 * @param {string|null|undefined} s
 * @returns {Date|null}  null for null/empty; otherwise a Date
 */
export function parseUtc(s) {
  if (!s) return null;
  if (s instanceof Date) return s;
  const str = String(s);
  // Already has an explicit tz? Z, +HH:MM, -HH:MM at the end
  const hasTz = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(str);
  return new Date(hasTz ? str : `${str}Z`);
}

/**
 * Format a backend datetime as a local date+time string.
 * Same as new Date(s).toLocaleString() but timezone-correct.
 */
export function formatUtcDateTime(s, options) {
  const d = parseUtc(s);
  if (!d) return '—';
  return d.toLocaleString(undefined, options);
}

/**
 * Format a backend datetime as a local time string (HH:MM:SS or HH:MM).
 */
export function formatUtcTime(s, options) {
  const d = parseUtc(s);
  if (!d) return '—';
  return d.toLocaleTimeString(undefined, options);
}

/**
 * Format a backend datetime as a local date string (e.g. Dec 16, 2026).
 */
export function formatUtcDate(s, options) {
  const d = parseUtc(s);
  if (!d) return '—';
  return d.toLocaleDateString(undefined, options);
}