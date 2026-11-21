import type { Rarity } from '../types';
import { apiRequest } from './client';

/** A collectible card, and how many copies of it you own per rarity. */
export type Card = {
  /** `<kind>:<key>`, e.g. `kanji:一`. */
  id: string;
  /** What kind of card: `kanji` for now. */
  kind: string;
  /** What the card shows large: the kanji. */
  face: string;
  meanings: Record<string, string>;
  onyomi: string[];
  kunyomi: string[];
  /** The set it belongs to: the first course that teaches the kanji. */
  set: string | null;
  /** Still dropping from chests (false: owned, but no longer in any course). */
  in_pool: boolean;
  /** Copies per rarity; only rarities with at least one. */
  owned: Partial<Record<Rarity, number>>;
};

export type CardCollection = {
  cards: Card[];
  /** Cards in the pool, and how many of them you have. */
  total: number;
  collected: number;
  /** Copies of one rarity that combine into one of the next. */
  combine_count: number;
  /** Every rarity, most common first. */
  rarities: Rarity[];
};

export function fetchCollection(signal?: AbortSignal): Promise<CardCollection> {
  return apiRequest<CardCollection>('/cards', { signal });
}

/** `combine_count` copies at `rarity` become one copy at the next rarity. */
export function combineCards(cardId: string, rarity: Rarity): Promise<{ card: Card; made: Rarity }> {
  return apiRequest<{ card: Card; made: Rarity }>('/cards/combine', {
    method: 'POST',
    body: { card_id: cardId, rarity },
  });
}

/** A copy of a card that came out of a chest. */
export type CardDrop = { card: Card; rarity: Rarity; new: boolean };
