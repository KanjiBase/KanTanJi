import type { Language } from '../../i18n';
import type { KanjiStatus } from '../../types';

/** 0.756 → "76 %" in Czech, "76%" in English. */
export function percent(value: number | null | undefined, language: Language): string {
  if (value === null || value === undefined) return '—';
  const rounded = Math.round(value * 100);
  return language === 'cs' ? `${rounded} %` : `${rounded}%`;
}

/** A day of a series, short: "12 Nov" / "12. 11.". */
export function shortDay(iso: string, language: Language): string {
  const date = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  return new Intl.DateTimeFormat(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    day: 'numeric',
    month: language === 'cs' ? 'numeric' : 'short',
    timeZone: 'UTC',
  }).format(date);
}

/** A moment, as a date: "12 Nov 2026". */
export function longDay(iso: string, language: Language): string {
  return new Intl.DateTimeFormat(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(iso));
}

/** Whole days between a moment and now. */
export function daysAgo(iso: string): number {
  return Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 86_400_000));
}

/** Grouping order of the kanji grid: the ones needing work first. */
export const STATUS_ORDER: KanjiStatus[] = ['weak', 'learning', 'strong', 'few'];
