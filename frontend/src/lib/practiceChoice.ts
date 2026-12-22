import AsyncStorage from '@react-native-async-storage/async-storage';

import type { ExerciseOptions } from '../exercises/base';
import { REQUIRE_KANJI } from '../exercises/imi_to_reading';

/**
 * What the Practise page last had chosen, so it opens on it again: the
 * exercise, the deck, the deck filter, the exercises' switches, and for each
 * deck the lessons and tags picked in it.
 *
 * Kept on this device only (AsyncStorage, like the language and the theme),
 * one entry per account so two people sharing a device keep their own; a
 * guest has one too. Nothing here is sent anywhere. A choice that no longer
 * fits (a deck gone, a lesson renamed) is simply not applied: the page checks
 * every value against what it has before using it.
 */
export type DeckChoice = {
  lessons?: string[];
  tags?: string[];
  /** When it was last changed, so the oldest are dropped first. */
  at: number;
};

export type PracticeChoice = {
  mode?: string;
  deckId?: string;
  source?: string;
  options?: ExerciseOptions;
  decks?: Record<string, DeckChoice>;
};

const PREFIX = '@kantanji/practiceChoice/';
/** Lessons and tags are remembered for this many decks, the latest first. */
const MAX_DECKS = 40;

const keyFor = (userId: string | null) => `${PREFIX}${userId ?? 'guest'}`;

const strings = (value: unknown): string[] | undefined =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : undefined;

function savedOptions(data: Record<string, unknown>): ExerciseOptions {
  if (data.options && typeof data.options === 'object') {
    return Object.fromEntries(Object.entries(data.options).map(([key, on]) => [key, on === true]));
  }
  // Saved before exercises had switches of their own.
  return { [REQUIRE_KANJI]: data.requireKanji === true };
}

/** The saved choice, or nothing; a damaged entry reads as nothing. */
export async function loadPracticeChoice(userId: string | null): Promise<PracticeChoice> {
  try {
    const raw = await AsyncStorage.getItem(keyFor(userId));
    if (!raw) return {};
    const data = JSON.parse(raw) as Record<string, unknown>;
    const decks: Record<string, DeckChoice> = {};
    if (data.decks && typeof data.decks === 'object') {
      for (const [id, value] of Object.entries(data.decks as Record<string, Record<string, unknown>>)) {
        if (!value || typeof value !== 'object') continue;
        decks[id] = {
          lessons: strings(value.lessons),
          tags: strings(value.tags),
          at: typeof value.at === 'number' ? value.at : 0,
        };
      }
    }
    return {
      mode: typeof data.mode === 'string' ? data.mode : undefined,
      deckId: typeof data.deckId === 'string' ? data.deckId : undefined,
      source: typeof data.source === 'string' ? data.source : undefined,
      options: savedOptions(data),
      decks,
    };
  } catch {
    return {};
  }
}

/** Writes the choice in the background; a failure only means it is not remembered. */
export function savePracticeChoice(userId: string | null, choice: PracticeChoice): void {
  const decks = Object.entries(choice.decks ?? {})
    .sort(([, a], [, b]) => b.at - a.at)
    .slice(0, MAX_DECKS);
  const kept: PracticeChoice = { ...choice, decks: Object.fromEntries(decks) };
  void AsyncStorage.setItem(keyFor(userId), JSON.stringify(kept)).catch(() => undefined);
}
