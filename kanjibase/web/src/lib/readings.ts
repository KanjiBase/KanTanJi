// Readings carry an importance: 0 = main, 1 = "−", 2 = "−−" (the sheets'
// "onyomi-"). Entries saved before that hold plain strings.
import type { KanjiData, Reading } from "../api/types";

export function readingList(value: unknown): Reading[] {
  if (!Array.isArray(value)) return [];
  return value.map((r) => (typeof r === "string" ? { text: r, significance: 0 } : (r as Reading)));
}

/** Kanji data with readings in the current shape, so untouched entries compare equal. */
export function normalizeKanji(data: KanjiData): KanjiData {
  return { ...data, onyomi: readingList(data.onyomi), kunyomi: readingList(data.kunyomi) };
}

/** Importance marker for display: "", " (−)", " (−−)". A dash inside a reading
 * (もう・し-) is part of the reading, hence the brackets. */
export function importanceMark(significance: number | undefined): string {
  return significance ? ` (${"−".repeat(significance)})` : "";
}

export function formatReading(r: Reading): string {
  return r.text + importanceMark(r.significance);
}

/** Split typed readings; a reading that was there before keeps its importance. */
export function parseReadings(text: string, before: Reading[]): Reading[] {
  const known = new Map(before.map((r) => [r.text, r.significance]));
  return text
    .split(/[,、]+/)
    .map((r) => r.trim().replace(/\./g, "・"))
    .filter(Boolean)
    .map((r) => ({ text: r, significance: known.get(r) ?? 0 }));
}
