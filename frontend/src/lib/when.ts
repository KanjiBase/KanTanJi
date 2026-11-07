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

/** Whether an ISO timestamp is already behind us. */
export function isPast(iso: string | null | undefined, now = Date.now()): boolean {
  return Boolean(iso) && Date.parse(iso as string) <= now;
}
