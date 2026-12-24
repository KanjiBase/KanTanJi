import type { Classroom, ClassStudy, DeckMeta, Lesson } from '../types';
import type { ClassDecksChoice, DeckChoice, FocusChoice, PracticeChoice } from './preferences';

/**
 * What studying for a class means: which class, its decks, and the lessons
 * to start from.
 */

/**
 * The class that was entered; `null` is all of the learner's study: none was,
 * it was left on purpose, or they are no longer in it.
 */
export function focusedClass(classrooms: Classroom[], choice: FocusChoice | null): Classroom | null {
  return classrooms.find((room) => room.id === choice?.classroom_id) ?? null;
}

/** What the class studies, from where it is now; then all it has opened so far. */
export function classStudies(room: Classroom): ClassStudy[] {
  return [...(room.current ?? []), ...room.studies];
}

/**
 * The class's decks among those the learner has: where it is now, what else it
 * studies, what else is shared with it, then the learner's own listed under it.
 */
export function classDecks<D extends DeckMeta>(decks: D[], room: Classroom, own: ClassDecksChoice | null = null): D[] {
  const ids = [...new Set([...classStudies(room).map((study) => study.deck_id), ...room.deck_ids])];
  return [...ids.flatMap((id) => decks.find((deck) => deck.id === id) ?? []), ...ownDecksUnder(decks, room, own)];
}

/** The learner's own decks they list under a class, without those the class has anyway. */
export function ownDecksUnder<D extends DeckMeta>(decks: D[], room: Classroom, own: ClassDecksChoice | null): D[] {
  const theirs = new Set([...classStudies(room).map((study) => study.deck_id), ...room.deck_ids]);
  return decks.filter((deck) => deck.is_owner && own?.deck_ids.includes(deck.id) && !theirs.has(deck.id));
}

/** What to start from in a deck: the lessons the class is at, or else all it has opened of it. */
export function studyOf(room: Classroom | null, deckId: string | null): ClassStudy | null {
  return (room && classStudies(room).find((study) => study.deck_id === deckId)) ?? null;
}

/** The decks a class can study: courses and the teacher's own (the server checks). */
export const teachable = (decks: DeckMeta[]): DeckMeta[] =>
  decks.filter((deck) => deck.kind === 'library' || deck.is_owner);

/** The deck to open on: the one picked last if it is offered, else the first. */
export function startingDeck<D extends DeckMeta>(offered: D[], choice: PracticeChoice | null): D | null {
  return offered.find((deck) => deck.id === choice?.deck_id) ?? offered[0] ?? null;
}

const sameLessons = (a: string[] | null | undefined, b: string[] | null | undefined): boolean =>
  JSON.stringify([...(a ?? [])].sort()) === JSON.stringify([...(b ?? [])].sort());

/** All a class covers of a deck, to tell when that changes: its lessons and its kanji. */
export const coverage = (study: ClassStudy | null): string[] | null =>
  study && (study.lesson_keys || study.characters) ? [...(study.lesson_keys ?? []), ...(study.characters ?? [])] : null;

/**
 * The kanji to start from in a deck, when the class covers it by kanji: those,
 * and those of the lessons it covers besides. None once the learner has made
 * their own pick, until the class goes on.
 */
export function pickedCharacters(
  study: ClassStudy | null,
  saved: DeckChoice | null | undefined,
  lessons: Lesson[],
): string[] {
  if (!study?.characters?.length) return [];
  if (saved?.lessons && sameLessons(saved.class_lessons, coverage(study))) return [];
  const taught = lessons.filter((lesson) => study.lesson_keys?.includes(lesson.key)).flatMap((lesson) => lesson.kanji);
  return [...new Set([...taught, ...study.characters])];
}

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
  // Covered by kanji too, it is not lessons that are chosen (`pickedCharacters`).
  const covered = study?.characters?.length ? [] : study?.lesson_keys ?? [];
  const gone = covered.length > 0 && present(covered).length === 0;
  if (saved?.lessons && (study === null || sameLessons(saved.class_lessons, coverage(study)))) {
    return { lessons: present(saved.lessons), gone };
  }
  return { lessons: present(covered), gone };
}
