import { refOf } from '../exercises/items';
import { CARDS } from '../exercises/registry';
import type { Classroom, DeckDetail, DeckMeta } from '../types';
import { classStudies } from './focus';
import { wordLesson } from './lessons';
import { itemLevels, type Level } from './memory';
import { byName } from './naturalOrder';
import type { Schedule } from './schedule';

/**
 * How far along a deck is. Shares of what is known only: how much is left, or
 * waits, is said nowhere (PRINCIPLES.md, 9). Where the learner is in the order
 * they follow is in `deckUnits.ts`.
 */

/** Known: remembered for a week or longer. */
const KNOWN: Level = 2;
/** A lesson is behind the learner once this share of it is known: a few stubborn words do not hold them back. */
export const BEHIND = 0.8;

export type LessonProgress = { key: string; known: number };
export type DeckProgress = {
  /** The share that is known, 0 to 1. */
  known: number;
  /** When anything in it was last practised (ms), or `null`. */
  practisedAt: number | null;
  lessons: LessonProgress[];
};

/** What is in a deck, as the schedule names it, with the lesson and the kanji each is under. */
function itemsByLesson(deck: DeckDetail, language: string | null): { ref: string; lesson: string | null; kanji: string }[] {
  const entryOf = new Map(deck.entries.flatMap((entry) => entry.vocab.map((word) => [word.id, entry] as const)));
  return CARDS[0].pool(deck, { language }).map((item) => {
    if (item.type === 'kanji') return { ref: refOf(item), lesson: item.entry.lesson ?? null, kanji: item.entry.kanji };
    const entry = entryOf.get(item.id)!;
    return { ref: refOf(item), lesson: wordLesson(entry, item.word), kanji: entry.kanji };
  });
}

/** `before`: kanji that count as known, with the words under them, whatever the schedule says. */
export function deckProgress(
  deck: DeckDetail,
  schedule: Schedule,
  language: string | null,
  before: ReadonlySet<string> = new Set(),
): DeckProgress {
  const items = itemsByLesson(deck, language);
  const refs = new Set(items.map((item) => item.ref));
  const levels = itemLevels(schedule, refs);
  const behind = new Set(items.filter((item) => before.has(item.kanji)).map((item) => item.ref));
  const share = (among: ReadonlySet<string>): number =>
    among.size ? [...among].filter((ref) => behind.has(ref) || (levels.get(ref) ?? 0) >= KNOWN).length / among.size : 0;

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

export type DeckSort = 'order' | 'practised' | 'progress' | 'name';

/** `place` is where a deck belongs in the order that is followed; those that do not come last. */
export function sortDecks<D extends { title: string; progress: DeckProgress | null; place?: number | null }>(
  decks: D[],
  sort: DeckSort,
): D[] {
  const value = (deck: D): number =>
    sort === 'practised'
      ? (deck.progress?.practisedAt ?? 0)
      : sort === 'progress'
        ? (deck.progress?.known ?? 0)
        : sort === 'order'
          ? -(deck.place ?? Number.MAX_SAFE_INTEGER)
          : 0;
  return [...decks].sort((a, b) => value(b) - value(a) || byName(a.title, b.title));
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
