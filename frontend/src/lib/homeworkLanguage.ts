import { canPractise, DEFAULT_MODE, exercisePool } from '../exercises/registry';
import type { Classroom, DeckDetail, StepSettings } from '../types';

export type HomeworkWords = {
  /** The words the homework covers. */
  total: number;
  /** Those of them that cannot be asked in the language. */
  missing: number;
  /** Whether what is left makes an exercise. */
  canStart: boolean;
};

/** The languages a student may choose from: those the teacher allows, or before there was a choice, the deck's. */
export function allowedLanguages(
  chosen: Pick<StepSettings, 'meaning_languages'>,
  deck: Pick<DeckDetail, 'languages'> | null,
): string[] {
  return chosen.meaning_languages ?? deck?.languages ?? [];
}

/**
 * The languages new homework allows until the teacher chooses: those of its
 * classes. A class without one, or with one the deck does not have, follows the
 * deck's first. The same rule as `_languages` on the server.
 */
export function defaultLanguages(classes: Pick<Classroom, 'meaning_language'>[], languages: string[]): string[] {
  const wanted = new Set(
    classes.map(({ meaning_language: own }) => (own && languages.includes(own) ? own : languages[0])),
  );
  return wanted.size > 0 ? languages.filter((code) => wanted.has(code)) : languages.slice(0, 1);
}

/**
 * The language homework starts in: the student's own if it is allowed, else
 * the first allowed. `null` for a deck without languages.
 */
export function homeworkLanguage(allowed: string[], own: string): string | null {
  return allowed.includes(own) ? own : (allowed[0] ?? null);
}

/** The words a step asks, as the generators take them. */
export const poolOf = (chosen: StepSettings) => ({
  lessonKeys: chosen.lesson_keys,
  maxLevel: chosen.max_level,
  labels: chosen.labels,
  characters: chosen.characters,
  readableTo: chosen.readable_to,
  wordIds: chosen.word_ids,
});

/** What homework loses in a language, against the words it covers: those of any allowed language. */
export function homeworkWords(
  deck: DeckDetail,
  chosen: StepSettings,
  language: string,
): HomeworkWords {
  const mode = chosen.mode ?? DEFAULT_MODE;
  const wordsIn = (code: string) =>
    exercisePool(deck, mode, { ...poolOf(chosen), language: code }).map((item) => item.id);
  const covered = new Set(allowedLanguages(chosen, deck).flatMap(wordsIn));
  const asked = new Set(wordsIn(language));
  return {
    total: covered.size,
    missing: [...covered].filter((id) => !asked.has(id)).length,
    canStart: canPractise(mode, asked.size),
  };
}
