import type { Exercise, GradedExercise } from '../exercises/base';
import type { SessionPart } from '../offline/session';
import type { DeckDetail } from '../types';
import { itemsSet, todaySet, trickySet, type Deal, type Library, type Picked } from './today';

/** A set the app picks, which any exercise can ask: today's, what keeps slipping, or these items. */
export type PracticeSet = 'today' | 'tricky' | 'items';

export function pickSet<E extends Exercise>(
  set: PracticeSet,
  exercises: readonly E[],
  deal: Deal & Library,
  items: readonly string[] = [],
): Picked<E>[] {
  if (set === 'items') return itemsSet(items, exercises, deal);
  return set === 'tricky' ? trickySet(deal, exercises) : todaySet(deal, exercises);
}

/** How many decks the server takes in one session. */
const MAX_DECKS = 20;

/**
 * What was picked, as the parts of a session. Each deck is there once, as the
 * server wants it, and whole: the picks are only asked first, so the wrong
 * options come from the rest of the deck too.
 */
export function partsOf(picked: Picked<GradedExercise>[], decks: DeckDetail[]): SessionPart[] {
  const byDeck = new Map<string, Picked<GradedExercise>[]>();
  for (const one of picked) byDeck.set(one.deckId, [...(byDeck.get(one.deckId) ?? []), one]);
  return [...byDeck].slice(0, MAX_DECKS).flatMap(([deckId, own]) => {
    const deck = decks.find((one) => one.id === deckId);
    if (!deck) return [];
    const exercises = [...new Set(own.map((one) => one.exercise.key))].map((mode) => {
      const first = own.filter((one) => one.exercise.key === mode).map((one) => one.item.id);
      return { mode, questionCount: first.length, first };
    });
    return [{ deck, exercises }];
  });
}
