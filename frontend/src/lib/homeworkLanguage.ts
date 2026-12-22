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

/**
 * The language homework starts in: the teacher's, else the student's own if
 * the deck has it, else the deck's first. `null` for a deck without languages.
 */
export function homeworkLanguage(
  assignment: Pick<Assignment, 'meaning_language'>,
  languages: string[],
  own: string,
): string | null {
  const wanted = [assignment.meaning_language, own].find((code) => code && languages.includes(code));
  return wanted ?? languages[0] ?? null;
}

/**
 * What homework loses in a language, against the words it covers: those of the
 * teacher's language, or without one, those of any of the deck's languages.
 */
export function homeworkWords(
  deck: DeckDetail,
  assignment: Pick<Assignment, 'mode' | 'lesson_keys' | 'max_level' | 'labels' | 'meaning_language'>,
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
  const covered = new Set(
    (assignment.meaning_language ? [assignment.meaning_language] : (deck.languages ?? [])).flatMap(wordsIn),
  );
  const asked = new Set(wordsIn(language));
  return {
    total: covered.size,
    missing: [...covered].filter((id) => !asked.has(id)).length,
    canStart: canPractise(mode, asked.size),
  };
}
