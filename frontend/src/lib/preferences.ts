import { REQUIRE_KANJI } from '../exercises/imi_to_reading';
import type { ExerciseOptions } from '../exercises/base';

/**
 * What an account chose in the app, the same on every device. The shapes are
 * the server's (`backend/app/models/preference.py`), which checks them.
 */

/** The class being studied for; `null` is "all my study", chosen on purpose. */
export type FocusChoice = { classroom_id: string | null };

/** The part of one deck last practised. */
export type DeckChoice = {
  lessons?: string[] | null;
  tags?: string[] | null;
  /** The lessons the class covered when these were picked (`pickedLessons`). */
  class_lessons?: string[] | null;
  /** When it was last changed, so the oldest are dropped first. */
  at: number;
};

/** What the Practise page last had chosen. */
export type PracticeChoice = {
  mode?: string | null;
  deck_id?: string | null;
  source?: string | null;
  options?: ExerciseOptions;
  decks?: Record<string, DeckChoice>;
};

/** What My progress last had chosen; `days` 0 is all time. */
export type ProgressChoice = {
  days: number;
  deck_id?: string | null;
  lesson?: string | null;
  mode?: string | null;
  skill?: string | null;
  source?: string | null;
  tags?: string[];
  /** A kind of mistake. */
  kind?: string | null;
};

/** How many flash cards a set of today has. */
export type TodayChoice = { size: 5 | 10 | 20 };

/** The exercise a set is asked in; without one, the cards by turns. */
export type BundleChoice = { mode?: string | null; options?: ExerciseOptions };
export type BundleName = 'review' | 'tricky' | 'favourites' | 'problems';
/** The exercise last chosen for each set. */
export type BundlesChoice = Partial<Record<BundleName, BundleChoice | null>>;

/** Adding words: the deck used last, and whose text was taken where KanjiBase had the word. */
export type WordsChoice = { deck_id?: string | null; kb_choice?: 'replace' | 'keep' | null };

/**
 * The learning order followed outside a class, chosen once (`null`: none, on
 * purpose), and the kanji the learner starts from: those before it are known.
 */
export type OrderChoice = { deck_id: string | null; start?: string | null };

/** A deck to learn: a part of an order, by its lesson, or a deck in one piece. */
export type UnitRef = { deck_id: string; lesson: string | null };
/** The decks new words come from. */
export type ActiveDecksChoice = { decks: UnitRef[] };

/** The learner's own decks they list under a class, for themselves alone. */
export type ClassDecksChoice = { deck_ids: string[] };

/** For one class, or for all of the learner's study. */
export type Scope = 'all' | (string & {});

export type PreferenceKey = 'focus' | 'today' | 'bundles' | 'words' | 'order' | 'activeDecks' | `practice:${Scope}` | `progress:${Scope}` | `classDecks:${string}`;

export type PreferenceValue<K extends PreferenceKey> = K extends 'focus'
  ? FocusChoice
  : K extends 'today'
    ? TodayChoice
    : K extends 'bundles'
      ? BundlesChoice
      : K extends 'words'
        ? WordsChoice
        : K extends 'order'
        ? OrderChoice
        : K extends 'activeDecks'
        ? ActiveDecksChoice
        : K extends `classDecks:${string}`
          ? ClassDecksChoice
          : K extends `practice:${string}`
            ? PracticeChoice
            : ProgressChoice;

/** Lessons and tags are remembered for this many decks, the latest first (the server's limit). */
const MAX_DECKS = 40;

/** `choice` with one deck's part changed, keeping the decks used last. */
export function withDeckChoice(
  choice: PracticeChoice,
  deckId: string,
  patch: Omit<DeckChoice, 'at'>,
  now: number,
): PracticeChoice {
  const decks = { ...choice.decks, [deckId]: { ...choice.decks?.[deckId], ...patch, at: now } };
  const kept = Object.entries(decks)
    .sort(([, a], [, b]) => b.at - a.at)
    .slice(0, MAX_DECKS);
  return { ...choice, decks: Object.fromEntries(kept) };
}

const text = (value: unknown): string | undefined => (typeof value === 'string' ? value : undefined);
const strings = (value: unknown): string[] | undefined =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : undefined;
const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' ? (value as Record<string, unknown>) : {};

/**
 * The choice an earlier version kept on this device only, and when it was
 * last known to change: a moment old enough to lose to a choice made since on
 * another device. `null` for an entry that cannot be read.
 */
export function legacyPracticeChoice(raw: string): { value: PracticeChoice; at: number } | null {
  let data: Record<string, unknown>;
  try {
    data = record(JSON.parse(raw));
  } catch {
    return null;
  }
  let value: PracticeChoice = {
    mode: text(data.mode),
    deck_id: text(data.deckId),
    source: text(data.source),
    options: data.options
      ? Object.fromEntries(Object.entries(record(data.options)).map(([key, on]) => [key, on === true]))
      : { [REQUIRE_KANJI]: data.requireKanji === true },
  };
  let at = 0;
  for (const [id, saved] of Object.entries(record(data.decks))) {
    const deck = record(saved);
    const changed = typeof deck.at === 'number' ? deck.at : 0;
    at = Math.max(at, changed);
    value = withDeckChoice(value, id, { lessons: strings(deck.lessons), tags: strings(deck.tags) }, changed);
  }
  return { value, at };
}
