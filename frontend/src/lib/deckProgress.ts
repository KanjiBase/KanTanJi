import { refOf } from '../exercises/items';
import { CARDS } from '../exercises/registry';
import type { Classroom, DeckDetail, DeckMeta } from '../types';
import { classStudies } from './focus';
import { wordLesson } from './lessons';
import { itemLevels, type Level } from './memory';
import type { OrderChoice } from './preferences';
import type { Schedule } from './schedule';

/**
 * How far along a deck is, and where the learner stands in the order they
 * follow (PRINCIPLES.md, 1). Shares of what is known only: how much is left,
 * or waits, is said nowhere (PRINCIPLES.md, 9).
 */

/** Known: remembered for a week or longer. */
const KNOWN: Level = 2;
/** A lesson is behind the learner once this share of it is known: a few stubborn words do not hold them back. */
const BEHIND = 0.8;

export type LessonProgress = { key: string; known: number };
export type DeckProgress = {
  /** The share that is known, 0 to 1. */
  known: number;
  /** When anything in it was last practised (ms), or `null`. */
  practisedAt: number | null;
  lessons: LessonProgress[];
};

/** What is in a deck, as the schedule names it, and the lesson each is in. */
function itemsByLesson(deck: DeckDetail, language: string | null): { ref: string; lesson: string | null }[] {
  const lessonOf = new Map(
    deck.entries.flatMap((entry) => entry.vocab.map((word) => [word.id, wordLesson(entry, word)] as const)),
  );
  return CARDS[0].pool(deck, { language }).map((item) => ({
    ref: refOf(item),
    lesson: item.type === 'word' ? (lessonOf.get(item.id) ?? null) : (item.entry.lesson ?? null),
  }));
}

export function deckProgress(deck: DeckDetail, schedule: Schedule, language: string | null): DeckProgress {
  const items = itemsByLesson(deck, language);
  const refs = new Set(items.map((item) => item.ref));
  const levels = itemLevels(schedule, refs);
  const share = (among: ReadonlySet<string>): number =>
    among.size ? [...among].filter((ref) => (levels.get(ref) ?? 0) >= KNOWN).length / among.size : 0;

  const inLesson = new Map((deck.lessons ?? []).map((lesson) => [lesson.key, new Set<string>()]));
  for (const { ref, lesson } of items) if (lesson !== null) inLesson.get(lesson)?.add(ref);

  let practisedAt: number | null = null;
  for (const state of schedule.states) {
    if (refs.has(state.item)) practisedAt = Math.max(practisedAt ?? 0, Date.parse(state.last_reviewed_at));
  }
  return { known: share(refs), practisedAt, lessons: [...inLesson].map(([key, among]) => ({ key, known: share(among) })) };
}

/** Whether a deck can be followed: it has an order of its own. */
export const canFollow = (deck: DeckMeta): boolean => (deck.lesson_count ?? 0) > 0;

/**
 * The lesson the learner is at, or `null` past the last one: from the one they
 * said they start from, the first that is not behind them. Without a say it is
 * the first after everything they know, since what comes before a known lesson
 * was learned somewhere else.
 */
export function currentLesson(lessons: LessonProgress[], from?: string | null): string | null {
  const behind = lessons.map((lesson) => lesson.known >= BEHIND);
  const chosen = from ? lessons.findIndex((lesson) => lesson.key === from) : -1;
  const start = chosen >= 0 ? chosen : behind.lastIndexOf(true) + 1;
  return lessons.find((_, index) => index >= start && !behind[index])?.key ?? null;
}

/** What a class goes by: its ordering, else the first deck it studies. */
export const classOrder = (room: Classroom): string | null =>
  room.ordering?.deck_id ?? classStudies(room)[0]?.deck_id ?? null;

/** The lesson of a deck that a class is at, by the lessons or the kanji it studies now. */
export function classLesson(room: Classroom, deck: DeckDetail): string | null {
  const study = classStudies(room).find((one) => one.deck_id === deck.id);
  const lessons = deck.lessons ?? [];
  const at =
    lessons.find((lesson) => study?.lesson_keys?.includes(lesson.key)) ??
    lessons.find((lesson) => lesson.kanji.some((kanji) => study?.characters?.includes(kanji)));
  return at?.key ?? null;
}

/** The kanji before the lesson the learner is at; all of them past the last one. */
export function kanjiBehind(deck: DeckDetail, current: string | null): Set<string> {
  const lessons = deck.lessons ?? [];
  const at = lessons.findIndex((lesson) => lesson.key === current);
  return new Set(lessons.slice(0, at < 0 ? lessons.length : at).flatMap((lesson) => lesson.kanji));
}

/** Where new cards come from: the order that is followed, and its lessons from the current one on. */
export type Following = { deckId: string; startWith: string[] };

export function following(
  decks: DeckDetail[],
  schedule: Schedule,
  choice: OrderChoice | null,
  language: string | null,
): Following | null {
  const deck = decks.find((one) => one.id === choice?.deck_id);
  if (!deck) return null;
  const keys = (deck.lessons ?? []).map((lesson) => lesson.key);
  const current = currentLesson(deckProgress(deck, schedule, language).lessons, choice?.lesson);
  return { deckId: deck.id, startWith: current === null ? [] : keys.slice(keys.indexOf(current)) };
}

export type DeckSort = 'practised' | 'progress' | 'name';

export function sortDecks<D extends { title: string; progress: DeckProgress | null }>(decks: D[], sort: DeckSort): D[] {
  const value = (deck: D): number =>
    sort === 'practised' ? (deck.progress?.practisedAt ?? 0) : sort === 'progress' ? (deck.progress?.known ?? 0) : 0;
  return [...decks].sort((a, b) => value(b) - value(a) || a.title.localeCompare(b.title));
}

export type DeckSource<D> = { classroom: Classroom | null; kanjibase: boolean; decks: D[] };

/** Decks that are not the learner's, by where they come from: KanjiBase, each class, and any other. */
export function sharedDecks<D extends DeckMeta>(decks: D[], rooms: Classroom[]): DeckSource<D>[] {
  const others = decks.filter((deck) => !deck.is_owner);
  const inClass = (room: Classroom, deck: D) =>
    room.deck_ids.includes(deck.id) || classStudies(room).some((study) => study.deck_id === deck.id);
  const shared = others.filter((deck) => deck.kind !== 'library');
  return [
    { classroom: null, kanjibase: true, decks: others.filter((deck) => deck.kind === 'library') },
    ...rooms.map((classroom) => ({
      classroom,
      kanjibase: false,
      decks: shared.filter((deck) => inClass(classroom, deck)),
    })),
    { classroom: null, kanjibase: false, decks: shared.filter((deck) => !rooms.some((room) => inClass(room, deck))) },
  ].filter((group) => group.decks.length > 0);
}
