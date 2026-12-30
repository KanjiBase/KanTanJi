/**
 * Dates as the teacher's forms type them and the cards print them.
 *
 * The forms take `YYYY-MM-DD HH:MM` in the device's own time zone (an ISO
 * string is accepted too); everything sent to the server is ISO in UTC.
 */

/** Parses `YYYY-MM-DD HH:MM` (or an ISO string) into an ISO timestamp; null if empty or unreadable. */
export function parseWhen(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = new Date(trimmed.includes('T') ? trimmed : trimmed.replace(' ', 'T'));
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

/** Whether a field holds something that is not a date (empty is fine). */
export function badWhen(value: string): boolean {
  return value.trim() !== '' && parseWhen(value) === null;
}

/** Whether this is a day of the calendar, typed as `YYYY-MM-DD`. */
export function isDay(value: string): boolean {
  const day = value.trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return false;
  // 31 February would turn into a day of March.
  const parsed = new Date(`${day}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(day);
}

/** An ISO timestamp back in the form the fields above accept. */
export function inputWhen(iso: string | null | undefined): string {
  if (!iso) return '';
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return '';
  const pad = (value: number) => String(value).padStart(2, '0');
  return (
    `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())} ` +
    `${pad(when.getHours())}:${pad(when.getMinutes())}`
  );
}

/** A short local date and time for a card: "12 Nov, 14:30". */
export function shortWhen(iso: string, language: string): string {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return iso;
  return when.toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** The same with its weekday, for a schedule: "Tue 3 Mar, 09:00". */
export function dayWhen(iso: string, language: string): string {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return iso;
  const day = when.toLocaleDateString(language === 'cs' ? 'cs-CZ' : 'en-GB', { weekday: 'short' });
  return `${day} ${shortWhen(iso, language)}`;
}

/** The weekdays' short names from Monday on. */
export function weekdayNames(language: string): string[] {
  return [1, 2, 3, 4, 5, 6, 7].map((day) =>
    // 1 January 2024 was a Monday.
    new Date(2024, 0, day).toLocaleDateString(language === 'cs' ? 'cs-CZ' : 'en-GB', { weekday: 'short' }),
  );
}

/** The device's time zone, such as `Europe/Prague`. */
export function deviceTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
}

/** Whether an ISO timestamp is already behind us. */
export function isPast(iso: string | null | undefined, now = Date.now()): boolean {
  return Boolean(iso) && Date.parse(iso as string) <= now;
}
