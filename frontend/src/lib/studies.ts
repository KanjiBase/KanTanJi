import type { ClassStudy } from '../types';

/** A study while its teacher edits it: `lesson_keys` empty is the whole deck. */
export type StudyDraft = { deck_id: string; lesson_keys: string[] };

export function draftOf(studies: Pick<ClassStudy, 'deck_id' | 'lesson_keys'>[]): StudyDraft[] {
  return studies.map(({ deck_id, lesson_keys }) => ({ deck_id, lesson_keys: lesson_keys ?? [] }));
}

/** `draft` with one deck moved up (-1) or down (1) the order it is studied in. */
export function moved(draft: StudyDraft[], index: number, by: -1 | 1): StudyDraft[] {
  const to = index + by;
  if (to < 0 || to >= draft.length) return draft;
  const next = [...draft];
  [next[index], next[to]] = [next[to], next[index]];
  return next;
}

/** Whether every lesson a study names has left the deck; `known` null is not known yet. */
export function lessonsGone(study: StudyDraft, known: ReadonlySet<string> | null): boolean {
  return known !== null && study.lesson_keys.length > 0 && !study.lesson_keys.some((key) => known.has(key));
}

/**
 * The draft as the server takes it. It refuses a lesson the deck does not
 * have, so those are left out; a study left with none is not the whole deck,
 * and has to be settled first (`lessonsGone`).
 */
export function studiesToSave(
  draft: StudyDraft[],
  lessons: Record<string, ReadonlySet<string>>,
): { deck_id: string; lesson_keys: string[] | null }[] {
  return draft.map(({ deck_id, lesson_keys }) => {
    const known = lessons[deck_id];
    const keys = known ? lesson_keys.filter((key) => known.has(key)) : lesson_keys;
    return { deck_id, lesson_keys: keys.length > 0 ? keys : null };
  });
}
