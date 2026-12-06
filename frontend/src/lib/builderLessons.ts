import { isKanaEntry } from '../offline/kana';
import type { DeckDetail, KanjiEntry, Lesson } from '../types';
import { wordLesson } from './lessons';

/**
 * A deck as the deck builder lays it out: lesson by lesson, every word in its
 * own lesson.
 *
 * A section (one kanji, or the deck's words without kanji) usually sits in one
 * lesson. When its words name different lessons — the words without kanji of
 * an imported textbook, filed lesson by lesson — it is split into one *view*
 * per lesson: the same entry with only that lesson's words. Selection works on
 * words (see `builderSelection`), so ticking a view takes just those words.
 */

/** Key of the group of words in no lesson the deck has. */
export const NO_LESSON = '*none';

export type LessonGroup = {
  /** Unique within the deck: the lesson's key, or `NO_LESSON`. */
  key: string;
  /** The lesson; null for "Not in a lesson" and for a deck without lessons. */
  lesson: Lesson | null;
  /** The words without kanji in it (one view of the kana section), if any. */
  kana: KanjiEntry | null;
  /** Its kanji, whole or as views, in deck order. */
  kanji: KanjiEntry[];
};

/** Every section of the group: its words without kanji first, then its kanji. */
export function groupEntries(group: LessonGroup): KanjiEntry[] {
  return group.kana ? [group.kana, ...group.kanji] : group.kanji;
}

/** How many words a group holds. */
export function groupWordCount(group: LessonGroup): number {
  return groupEntries(group).reduce((total, entry) => total + entry.vocab.length, 0);
}

/**
 * The deck's lessons in order, each with its sections, then the words in no
 * lesson. A lesson nothing is in is left out. A deck without lessons is one
 * group holding everything.
 */
export function lessonGroups(deck: Pick<DeckDetail, 'entries' | 'lessons'>): LessonGroup[] {
  const lessons = deck.lessons ?? [];
  if (lessons.length === 0) {
    const kana = deck.entries.find(isKanaEntry) ?? null;
    return [{ key: NO_LESSON, lesson: null, kana, kanji: deck.entries.filter((entry) => !isKanaEntry(entry)) }];
  }

  const known = new Set(lessons.map((lesson) => lesson.key));
  const groups = new Map<string, LessonGroup>();
  for (const lesson of lessons) groups.set(lesson.key, { key: lesson.key, lesson, kana: null, kanji: [] });
  const none: LessonGroup = { key: NO_LESSON, lesson: null, kana: null, kanji: [] };

  const groupOf = (lesson: string | null | undefined) =>
    lesson != null && known.has(lesson) ? lesson : NO_LESSON;

  for (const entry of deck.entries) {
    // The entry's words by lesson, in their order; a key the deck lacks is "none".
    const byLesson = new Map<string, KanjiEntry['vocab']>();
    // A kanji without words still shows, in its own lesson.
    if (entry.vocab.length === 0) byLesson.set(groupOf(entry.lesson), []);
    for (const item of entry.vocab) {
      const key = groupOf(wordLesson(entry, item));
      const words = byLesson.get(key);
      if (words) words.push(item);
      else byLesson.set(key, [item]);
    }
    for (const [key, words] of byLesson) {
      const group = key === NO_LESSON ? none : groups.get(key)!;
      // One lesson for all of it: the entry itself, so a whole kanji stays whole.
      const part = byLesson.size === 1 ? entry : { ...entry, vocab: words };
      if (isKanaEntry(entry)) group.kana = part;
      else group.kanji.push(part);
    }
  }

  return [...lessons.map((lesson) => groups.get(lesson.key)!), none].filter(
    (group) => group.kana !== null || group.kanji.length > 0,
  );
}
