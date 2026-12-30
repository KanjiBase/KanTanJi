import type { Classroom, ClassStudy, DeckMeta } from '../types';
import type { ClassDecksChoice, FocusChoice } from './preferences';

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

/** The decks a class can study: courses and the teacher's own (the server checks). */
export const teachable = (decks: DeckMeta[]): DeckMeta[] =>
  decks.filter((deck) => deck.kind === 'library' || deck.is_owner);
