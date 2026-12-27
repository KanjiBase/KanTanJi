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
  /** The course it belongs to: the first course that teaches the kanji. */
  set: string | null;
  /** Its set, a lesson of that course (`CardSet.key`), and the lesson's name, also per language. */
  set_key?: string | null;
  lesson?: string | null;
  lesson_names?: Record<string, string>;
  /** Still dropping from chests (false: owned, but no longer in any course). */
  in_pool: boolean;
  /** Copies per rarity; only rarities with at least one. */
  owned: Partial<Record<Rarity, number>>;
  /**
   * How firmly you know the kanji, 0 to 4 (`lib/memory.ts`), by itself or
   * through its words. Missing from a device copy from before cards had it.
   */
  level?: number;
  /**
   * Copies of one rarity that combine into one of the next for this card: one
   * fewer once its kanji is mastered. Null for a card handed out by a chest.
   */
  combine_need?: number | null;
};

/** A tier of a set: every card collected, every card rare or rarer, every kanji known for good. */
export type SetTier = 'gathered' | 'polished' | 'mastered';
export const SET_TIERS: SetTier[] = ['gathered', 'polished', 'mastered'];

/** One set of cards, a lesson of a course, and how far along it is. */
export type CardSet = {
  key: string;
  course: string | null;
  lesson: string | null;
  lesson_names: Record<string, string>;
  total: number;
  owned: number;
  rare_up: number;
  mastered: number;
  /** Tiers that have paid, and those reached and waiting to be claimed. */
  claimed: SetTier[];
  ready: SetTier[];
};

/** Today's wanted card: right answers today on its words earn it. */
export type Wish = {
  card: Card;
  progress: number;
  need: number;
  claimed: boolean;
  /** Earned and not claimed yet. */
  ready: boolean;
  rarity: Rarity;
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
  /** Each lesson's set; missing from a server or device copy from before sets. */
  sets?: CardSet[];
  /** Today's wanted card; null with every card collected. */
  wanted?: Wish | null;
  /** Cards a karuta round takes; a round needs at least so many of your own. */
  karuta_calls?: number;
};

/** The device's offset from UTC: the wanted card is the learner's own day's. */
const dayQuery = () => `utc_offset_minutes=${-new Date().getTimezoneOffset()}`;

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
    const answer = await apiConditionalGet<CardCollection>(`/cards?${dayQuery()}`, local?.etag ?? null, signal);
    if (!answer.changed && local) return local.data;
    if (answer.changed) {
      await storage.write(CARDS_KEY, answer.data, answer.etag, store);
      return answer.data;
    }
    // A 304 for a copy we no longer have: ask again, unconditionally.
    const fresh = await apiRequest<CardCollection>(`/cards?${dayQuery()}`, { signal });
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
export type ClaimedCard = { card: Card; rarity: Rarity; count: number; new: boolean; wanted?: boolean };

/**
 * Every card practice has earned and not claimed yet, added to the
 * collection, with today's wanted card once earned; an empty list when none
 * was waiting. Needs a connection: the server counts the right answers.
 */
export async function claimPracticeCards(): Promise<ClaimedCard[]> {
  const answer = await apiRequest<{ cards: ClaimedCard[] }>(`/cards/practice/claim?${dayQuery()}`, { method: 'POST' });
  return answer.cards;
}

/** One tier of a set, just paid: unopened chests, or only the set's stamp. */
export type ClaimedTier = { set: CardSet; tier: SetTier; chest: string | null; count: number };

/** Every set tier reached and not paid yet, paid. Needs a connection. */
export async function claimSets(): Promise<ClaimedTier[]> {
  const answer = await apiRequest<{ claimed: ClaimedTier[] }>('/cards/sets/claim', { method: 'POST' });
  return answer.claimed;
}

/** What a finished karuta round paid. */
export type KarutaOutcome = {
  bamboo: number;
  /** Cards taken whose kanji you know for good, each paying a little extra. */
  mastered: number;
  /** Among the day's paid rounds; later ones are played for fun. */
  paid: boolean;
  rounds_left: number;
  balance: number;
};

/**
 * A karuta round played to the end. `roundId` is made once per round, so a
 * retry is paid once. Needs a connection.
 */
export function finishKaruta(roundId: string, taken: string[]): Promise<KarutaOutcome> {
  return apiRequest<KarutaOutcome>('/cards/karuta/finish', {
    method: 'POST',
    body: { round_id: roundId, taken, utc_offset_minutes: -new Date().getTimezoneOffset() },
  });
}
