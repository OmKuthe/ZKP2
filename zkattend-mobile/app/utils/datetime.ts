// zkattend-mobile/app/utils/datetime.ts
/**
 * UTC datetime helpers (mobile).
 *
 * The backend serializes naive UTC strings ("2026-12-16T04:50:31").
 * `new Date(str)` treats those as local → wrong by the phone's UTC offset.
 * parseUtc() appends "Z" so JS parses them as UTC, then `.toLocale*()`
 * renders them in the phone's local timezone.
 */

export function parseUtc(s: string | Date | null | undefined): Date | null {
  if (!s) return null;
  if (s instanceof Date) return s;
  const str = String(s);
  const hasTz = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(str);
  return new Date(hasTz ? str : `${str}Z`);
}

export function formatUtcDateTime(
  s: string | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = parseUtc(s);
  if (!d) return '—';
  return d.toLocaleString(undefined, options);
}

export function formatUtcTime(
  s: string | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = parseUtc(s);
  if (!d) return '—';
  return d.toLocaleTimeString(undefined, options);
}

export function formatUtcDate(
  s: string | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = parseUtc(s);
  if (!d) return '—';
  return d.toLocaleDateString(undefined, options);
}