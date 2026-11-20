import type { KanjiEntry, VocabItem } from '../types';

/**
 * The lesson a word is taught in: its own, else its section's.
 *
 * A word names its own lesson only where it differs from its section's — today
 * a personal deck's words without kanji, each filed in a lesson of its own.
 * The server applies the same rule (`KanjiEntry.lesson_of`), and practice
 * filters by it, so every page that splits a deck into lessons asks here.
 */
export function wordLesson(
  entry: Pick<KanjiEntry, 'lesson'>,
  item: Pick<VocabItem, 'lesson'>,
): string | null {
  return item.lesson ?? entry.lesson ?? null;
}
