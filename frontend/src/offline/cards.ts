import type { CardExercise } from '../exercises/base';
import { refOf, type Item } from '../exercises/items';
import type { Reviewed } from '../lib/schedule';
import { CREDIT, type Rating } from './fsrs';

/** One flash card as it is dealt: which exercise, about what, out of which deck. */
export type FlashCard = {
  deckId: string;
  exercise: CardExercise;
  item: Item;
  /** Drawn over its outline, not yet from memory. */
  outline?: boolean;
};
export type RatedCard = { card: FlashCard; rating: Rating };

/**
 * A set of flash cards as a `practice.finished` operation: every card rated,
 * whether or not the set was seen to its end.
 */
export function cardsOperation(
  rated: RatedCard[],
  { language, startedAt, completedAt }: { language: string | null; startedAt: string; completedAt: string },
): Record<string, unknown> {
  return {
    decks: [...new Set(rated.map(({ card }) => card.deckId))].map((deck_id) => ({ deck_id })),
    meaning_language: language,
    started_at: startedAt,
    completed_at: completedAt,
    utc_offset_minutes: -new Date(completedAt).getTimezoneOffset(),
    answers: rated.map(({ card, rating }) => ({
      deck_id: card.deckId,
      mode: card.exercise.key,
      item: refOf(card.item),
      rating,
    })),
    // Device-only: how many, for the garden, and what they say, for the schedule.
    local_cards: rated.length,
    local_schedule: rated.map(
      ({ card, rating }): Reviewed => ({ item: refOf(card.item), skill: card.exercise.skill, credit: CREDIT[rating] }),
    ),
  };
}
