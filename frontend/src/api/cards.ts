import { CARDS_KEY } from '../offline/cache';
import { storeOf } from '../offline/db';
import * as storage from '../offline/storage';
import type { Rarity } from '../types';
import { ApiError, apiConditionalGet, apiRequest } from './client';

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
  /**
   * Cards practice has earned and not claimed yet: a common card of a kanji
   * for every `practice_every` right answers on its words. Counted on the
   * server from synced practice; missing from a server or a device copy from
   * before there were such cards.
   */
  practice_waiting?: number;
  practice_every?: number;
};

/**
 * The collection, refreshing the copy on the device so it can be looked
 * through offline.
 *
 * Asks with the ETag of the local copy, as decks do, so the sync can re-check
 * it every time for the price of an empty 304. Falls back to the local copy
 * when the server cannot be reached at all.
 */
export async function fetchCollection(signal?: AbortSignal): Promise<CardCollection> {
  const store = storage.currentStore();
  const local = await storage.read<CardCollection>(CARDS_KEY);
  try {
    const answer = await apiConditionalGet<CardCollection>('/cards', local?.etag ?? null, signal);
    if (!answer.changed && local) return local.data;
    if (answer.changed) {
      await storage.write(CARDS_KEY, answer.data, answer.etag, store);
      return answer.data;
    }
    // A 304 for a copy we no longer have: ask again, unconditionally.
    const fresh = await apiRequest<CardCollection>('/cards', { signal });
    await storage.write(CARDS_KEY, fresh, null, store);
    return fresh;
  } catch (error) {
    if (error instanceof ApiError && error.isNetworkError && local) return local.data;
    throw error;
  }
}

/** The collection as it was last seen, with when; null if never. */
export async function cachedCollection(): Promise<{ collection: CardCollection; savedAt: number } | null> {
  const local = await storage.read<CardCollection>(CARDS_KEY);
  return local ? { collection: local.data, savedAt: local.savedAt } : null;
}

/**
 * Keep the local copy in step with a change made on the server (combining).
 * Without an ETag, so the next sync fetches the server's own version. `userId`
 * is whose collection it is, who may have signed out since.
 */
export async function keepCollection(collection: CardCollection, userId: string): Promise<void> {
  const store = storeOf(userId);
  if (store) await storage.write(CARDS_KEY, collection, null, store);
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

/** Copies of one card claimed for practice. */
export type ClaimedCard = { card: Card; rarity: Rarity; count: number; new: boolean };

/**
 * Every card practice has earned and not claimed yet, added to the
 * collection; an empty list when none was waiting. Needs a connection: the
 * server counts the right answers.
 */
export async function claimPracticeCards(): Promise<ClaimedCard[]> {
  const answer = await apiRequest<{ cards: ClaimedCard[] }>('/cards/practice/claim', { method: 'POST' });
  return answer.cards;
}
