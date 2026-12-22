import { canPractise, exercisePool } from '../offline/generators';
import type { Assignment, DeckDetail } from '../types';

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
  assignment: Pick<Assignment, 'meaning_languages'>,
  deck: Pick<DeckDetail, 'languages'> | null,
): string[] {
  return assignment.meaning_languages ?? deck?.languages ?? [];
}

/**
 * The language homework starts in: the student's own if it is allowed, else
 * the first allowed. `null` for a deck without languages.
 */
export function homeworkLanguage(allowed: string[], own: string): string | null {
  return allowed.includes(own) ? own : (allowed[0] ?? null);
}

/** What homework loses in a language, against the words it covers: those of any allowed language. */
export function homeworkWords(
  deck: DeckDetail,
  assignment: Pick<Assignment, 'mode' | 'lesson_keys' | 'max_level' | 'labels' | 'meaning_languages'>,
  language: string,
): HomeworkWords {
  const mode = assignment.mode ?? 'tango_to_imi';
  const wordsIn = (code: string) =>
    exercisePool(deck, mode, {
      lessonKeys: assignment.lesson_keys,
      maxLevel: assignment.max_level,
      labels: assignment.labels,
      language: code,
    }).map((item) => item.id);
  const covered = new Set(allowedLanguages(assignment, deck).flatMap(wordsIn));
  const asked = new Set(wordsIn(language));
  return {
    total: covered.size,
    missing: [...covered].filter((id) => !asked.has(id)).length,
    canStart: canPractise(mode, asked.size),
  };
}
