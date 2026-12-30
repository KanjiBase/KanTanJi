import { REQUIRE_KANJI } from '../exercises/imi_to_reading';
import type { ExerciseOptions } from '../exercises/base';
import type { Script } from './script';

/**
 * What an account chose in the app, the same on every device. The shapes are
 * the server's (`backend/app/models/preference.py`), which checks them.
 */

/** The class being studied for; `null` is "all my study", chosen on purpose. */
export type FocusChoice = { classroom_id: string | null };

/** A deck as the learner sees it: a part of an order, by its lesson, or a deck in one piece. */
export type UnitRef = { deck_id: string; lesson: string | null };

/** A practice put together by hand (`practicePlan.ts`). */
export type PracticeSetup = {
  exercises: string[];
  /**
   * The decks being learned, or what the class is at, as they are when it
   * starts; or these. Or, instead of decks, a kind of word (`DeckFilter`):
   * those already known, all of the learner's own decks, or all of KanjiBase's.
   */
  decks: 'active' | 'class' | 'known' | 'mine' | 'kanjibase' | UnitRef[];
  /** Only words with one of these tags. */
  labels?: string[];
  /** Only words whose every kanji the deck has taught by then. */
  readable?: boolean;
  options?: ExerciseOptions;
  count: number;
  /** Every word in every exercise, instead of the one it is known least in. */
  every?: boolean;
};

/** What custom practice last had chosen, and what the class covered then. */
export type PracticeChoice = { setup?: PracticeSetup | null; class_covers?: string[] | null };

/** Decks, with any of `gone` (or a part of one) named as what it became, once. */
export function decksReplaced(refs: UnitRef[], gone: readonly string[], into: readonly UnitRef[]): UnitRef[] {
  const others = refs.filter((ref) => !gone.includes(ref.deck_id));
  if (others.length === refs.length) return refs;
  const has = (ref: UnitRef) => others.some((one) => one.deck_id === ref.deck_id && one.lesson === ref.lesson);
  return [...others, ...into.filter((ref) => !has(ref))];
}

/** A practice saved under a name. */
export type SavedSetup = { id: string; name: string; setup: PracticeSetup };
export type SetupsChoice = { setups: SavedSetup[] };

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

/** How many a set of today has. */
export type TodayChoice = { size: number };

/** The exercise a set is asked in; without one, the cards by turns. */
export type BundleChoice = {
  mode?: string | null;
  options?: ExerciseOptions;
  /** How many it asks; without one, as many as the set usually has. */
  size?: number | null;
};
export type BundleName = 'review' | 'tricky' | 'favourites' | 'problems' | 'new' | 'draw';
/** The exercise last chosen for each set. */
export type BundlesChoice = Partial<Record<BundleName, BundleChoice | null>>;

/** Adding words: the deck used last, and whose text was taken where KanjiBase had the word. */
export type WordsChoice = { deck_id?: string | null; kb_choice?: 'replace' | 'keep' | null };

/**
 * The learning order followed outside a class, chosen once (`null`: none, on
 * purpose), and the kanji the learner starts from: those before it are known.
 */
export type OrderChoice = { deck_id: string | null; start?: string | null };

/** The decks new words come from. */
export type ActiveDecksChoice = { decks: UnitRef[] };

/** How Japanese is written on screen (`lib/script.ts`). */
/** Furigana waits for a tap anywhere on a card, or is always shown. */
export type FuriganaChoice = 'tap' | 'always';

/** How Japanese is written on screen (`lib/script.ts`), and when furigana shows. */
export type ScriptChoice = { script: Script; furigana?: FuriganaChoice };

/** The learner's own decks they list under a class, for themselves alone. */
export type ClassDecksChoice = { deck_ids: string[] };

/** For one class, or for all of the learner's study. */
export type Scope = 'all' | (string & {});

export type PreferenceKey = 'focus' | 'today' | 'bundles' | 'words' | 'order' | 'activeDecks' | 'setups' | 'script' | `practice:${Scope}` | `progress:${Scope}` | `classDecks:${string}`;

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
        : K extends 'setups'
        ? SetupsChoice
        : K extends 'script'
        ? ScriptChoice
        : K extends `classDecks:${string}`
          ? ClassDecksChoice
          : K extends `practice:${string}`
            ? PracticeChoice
            : ProgressChoice;

const text = (value: unknown): string | undefined => (typeof value === 'string' ? value : undefined);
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
  const mode = text(data.mode);
  const options = data.options
    ? Object.fromEntries(Object.entries(record(data.options)).map(([key, on]) => [key, on === true]))
    : { [REQUIRE_KANJI]: data.requireKanji === true };
  const at = Object.values(record(data.decks)).map((deck) => record(deck).at);
  return {
    value: mode ? { setup: { exercises: [mode], decks: 'active', options, count: 10 } } : {},
    at: Math.max(0, ...at.filter((one): one is number => typeof one === 'number')),
  };
}
