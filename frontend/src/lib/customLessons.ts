import type { CustomLesson } from '../types';
import { lessonsToInput, type DraftLesson } from './importDraft';

/**
 * A built (custom) deck's own lessons, as the deck builder edits them.
 *
 * A built deck takes its kanji from several decks, each in lessons of its
 * own, so its lessons are kept apart from theirs: every kanji (by character,
 * so the same kanji from two decks is in one lesson) and every word without
 * kanji (by id) is in at most one of them. Pure functions, so the page holds
 * nothing but this state.
 *
 * What is put in a lesson is remembered even while it is not picked, so
 * unticking a kanji and ticking it back keeps its lesson; the server keeps
 * only what the deck has.
 */
export type BuiltLessons = {
  /** In order. A new lesson's key is made up here; the server gives it a real one. */
  lessons: DraftLesson[];
  /** Kanji (by character) → its lesson's key. */
  kanji: ReadonlyMap<string, string>;
  /** Words without kanji (by id) → its lesson's key. */
  words: ReadonlyMap<string, string>;
};

/** What some things are in: one lesson's key, none (`null`), or several. */
export const MIXED = '*mixed';
export type LessonValue = string | null | typeof MIXED;

/** Some of a deck's kanji (by character) and words without kanji (by id). */
export type LessonTarget = { kanji?: readonly string[]; words?: readonly string[] };

/** What the deck has: the kanji and the words without kanji picked for it. */
export type InDeck = { kanji: ReadonlySet<string>; words: ReadonlySet<string> };

export const NO_LESSONS: BuiltLessons = { lessons: [], kanji: new Map(), words: new Map() };

/** A saved deck's lessons, as the server gives them. */
export function fromSaved(saved: CustomLesson[] | undefined): BuiltLessons {
  if (!saved || saved.length === 0) return NO_LESSONS;
  const kanji = new Map<string, string>();
  const words = new Map<string, string>();
  for (const lesson of saved) {
    for (const character of lesson.kanji) if (!kanji.has(character)) kanji.set(character, lesson.key);
    for (const id of lesson.vocab_ids) if (!words.has(id)) words.set(id, lesson.key);
  }
  return { lessons: saved.map(({ key, name }) => ({ key, name })), kanji, words };
}

/** The lessons renamed, moved, added or removed. What was in a removed one is then in none. */
export function setLessons(state: BuiltLessons, lessons: DraftLesson[]): BuiltLessons {
  const keys = new Set(lessons.map((lesson) => lesson.key));
  const keep = (map: ReadonlyMap<string, string>) =>
    new Map([...map].filter(([, key]) => keys.has(key)));
  return { lessons, kanji: keep(state.kanji), words: keep(state.words) };
}

/** Put kanji and words without kanji into a lesson, or (`null`) into none. */
export function assign(state: BuiltLessons, target: LessonTarget, key: string | null): BuiltLessons {
  if (key !== null && !state.lessons.some((lesson) => lesson.key === key)) return state;
  const put = (map: ReadonlyMap<string, string>, members: readonly string[] | undefined) => {
    if (!members || members.length === 0) return map;
    const next = new Map(map);
    for (const member of members) {
      if (key === null) next.delete(member);
      else next.set(member, key);
    }
    return next;
  };
  return { ...state, kanji: put(state.kanji, target.kanji), words: put(state.words, target.words) };
}

/** Which lesson these are in: the one they all share, none, or `MIXED`. Nothing at all is none. */
export function lessonOf(state: BuiltLessons, target: LessonTarget): LessonValue {
  const found = new Set<string | null>();
  for (const character of target.kanji ?? []) found.add(state.kanji.get(character) ?? null);
  for (const id of target.words ?? []) found.add(state.words.get(id) ?? null);
  if (found.size > 1) return MIXED;
  const [only] = found;
  return only ?? null;
}

/** How many of the deck's kanji and words without kanji each lesson holds. */
export function lessonSizes(
  state: BuiltLessons,
  inDeck: InDeck,
): Map<string, { kanji: number; words: number }> {
  const sizes = new Map(state.lessons.map((lesson) => [lesson.key, { kanji: 0, words: 0 }]));
  for (const [character, key] of state.kanji) {
    const size = sizes.get(key);
    if (size && inDeck.kanji.has(character)) size.kanji += 1;
  }
  for (const [id, key] of state.words) {
    const size = sizes.get(key);
    if (size && inDeck.words.has(id)) size.words += 1;
  }
  return sizes;
}

/**
 * The lessons to send, in order, each with a name (an emptied one gets its
 * number) and what is in it, sorted, so equal states send equal lessons.
 */
export function lessonsPayload(state: BuiltLessons): CustomLesson[] {
  const members = new Map(state.lessons.map((lesson) => [lesson.key, { kanji: [] as string[], vocab_ids: [] as string[] }]));
  for (const [character, key] of state.kanji) members.get(key)?.kanji.push(character);
  for (const [id, key] of state.words) members.get(key)?.vocab_ids.push(id);
  return lessonsToInput(state.lessons).map(({ key, name }) => {
    const { kanji, vocab_ids } = members.get(key)!;
    return { key, name, kanji: [...kanji].sort(), vocab_ids: [...vocab_ids].sort() };
  });
}

/**
 * The keys the server gave the lessons just saved (`sent`, answered by
 * `saved`, in the same order): a new lesson's made-up key becomes its real
 * one, so the next save keeps the lesson rather than making it again.
 * Anything changed meanwhile is kept.
 */
export function withSavedKeys(state: BuiltLessons, sent: CustomLesson[], saved: CustomLesson[]): BuiltLessons {
  const rename = savedKeys(sent, saved);
  if (rename === null) return fromSaved(saved);
  const key = (value: string) => rename.get(value) ?? value;
  const renamed = (map: ReadonlyMap<string, string>) =>
    new Map([...map].map(([member, value]) => [member, key(value)] as [string, string]));
  return {
    lessons: state.lessons.map((lesson) => ({ ...lesson, key: key(lesson.key) })),
    kanji: renamed(state.kanji),
    words: renamed(state.words),
  };
}

/** `sent` with the keys the server gave them: what was saved, as the page holds it. */
export function sentWithSavedKeys(sent: CustomLesson[], saved: CustomLesson[]): CustomLesson[] {
  const rename = savedKeys(sent, saved);
  if (rename === null) return lessonsPayload(fromSaved(saved));
  return sent.map((lesson) => ({ ...lesson, key: rename.get(lesson.key) ?? lesson.key }));
}

function savedKeys(sent: CustomLesson[], saved: CustomLesson[]): Map<string, string> | null {
  if (sent.length !== saved.length) return null;
  return new Map(sent.map((lesson, index) => [lesson.key, saved[index].key]));
}
