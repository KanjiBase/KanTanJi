import type { Classroom, ClassStudy, DeckMeta } from '../types';
import type { DeckChoice, FocusChoice, PracticeChoice } from './preferences';

/**
 * What studying for a class means: which class, its decks, and the lessons
 * to start from.
 */

/**
 * The class being studied for; `null` is all of the learner's study.
 *
 * What they chose, as long as they are still in that class. Before any choice,
 * their class when there is just one to think of.
 */
export function focusedClass(classrooms: Classroom[], choice: FocusChoice | null): Classroom | null {
  if (choice?.classroom_id === null) return null;
  const chosen = classrooms.find((room) => room.id === choice?.classroom_id);
  if (chosen) return chosen;
  const current = classrooms.filter((room) => !room.archived);
  return current.length === 1 ? current[0] : null;
}

/** The class's decks among those the learner has: what it studies, then what else is shared with it. */
export function classDecks(decks: DeckMeta[], room: Classroom): DeckMeta[] {
  const ids = [...new Set([...room.studies.map((study) => study.deck_id), ...room.deck_ids])];
  return ids.flatMap((id) => decks.find((deck) => deck.id === id) ?? []);
}

export function studyOf(room: Classroom | null, deckId: string | null): ClassStudy | null {
  return room?.studies.find((study) => study.deck_id === deckId) ?? null;
}

/** The deck to open on: the one picked last if it is offered, else the first. */
export function startingDeck(offered: DeckMeta[], choice: PracticeChoice | null): DeckMeta | null {
  return offered.find((deck) => deck.id === choice?.deck_id) ?? offered[0] ?? null;
}

const sameLessons = (a: string[] | null | undefined, b: string[] | null | undefined): boolean =>
  JSON.stringify([...(a ?? [])].sort()) === JSON.stringify([...(b ?? [])].sort());

/**
 * The lessons to start from in a deck (none = the whole deck).
 *
 * The learner's own pick, until the teacher changes what the class covers:
 * then the class's lessons, which are also where everybody starts. Lessons the
 * deck no longer has are left out; `gone` when that is all the class covers,
 * which is not the same as covering the whole deck.
 */
export function pickedLessons(
  study: ClassStudy | null,
  saved: DeckChoice | null | undefined,
  known: ReadonlySet<string>,
): { lessons: string[]; gone: boolean } {
  const present = (keys: string[]) => keys.filter((key) => known.has(key));
  const covered = study?.lesson_keys ?? [];
  const gone = covered.length > 0 && present(covered).length === 0;
  if (saved?.lessons && (study === null || sameLessons(saved.class_lessons, study.lesson_keys))) {
    return { lessons: present(saved.lessons), gone };
  }
  return { lessons: present(covered), gone };
}
