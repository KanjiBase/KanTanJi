import { fetchDeck } from '../api/decks';
import type { DeckDetail, DeckMeta } from '../types';
import * as storage from './storage';

/**
 * What is available offline.
 *
 * Two different things end up cached, for two different reasons:
 *
 * - **Incidental**: whatever you happened to open is written through by the
 *   API module, so a connection dropping mid-session is survivable.
 * - **Deliberate**: a deck you explicitly saved. This is what makes offline
 *   practice dependable rather than lucky.
 *
 * Only the deliberate ones are listed as "available offline" in the UI.
 */

export const DECK_LIST_KEY = 'decks/list';

export function deckKey(deckId: string): string {
  return `decks/detail/${deckId}`;
}

/** Ids of decks the user explicitly saved. */
const SAVED_INDEX_KEY = 'decks/saved';

export type SavedDeck = {
  id: string;
  title: string;
  savedAt: number;
  /** Approximate bytes on disk. */
  bytes: number;
};

async function readIndex(): Promise<string[]> {
  return (await storage.readData<string[]>(SAVED_INDEX_KEY)) ?? [];
}

async function writeIndex(ids: string[]): Promise<void> {
  await storage.write(SAVED_INDEX_KEY, [...new Set(ids)]);
}

/**
 * Download a deck in full and mark it as available offline.
 *
 * `GET /decks/{id}` already returns everything the offline engine needs: every
 * word with its surface, reading, ruby segments and meaning, and every kanji
 * with its on/kun readings.
 */
export async function saveDeckOffline(deckId: string): Promise<DeckDetail> {
  const deck = await fetchDeck(deckId);
  await storage.write(deckKey(deckId), deck);
  await writeIndex([...(await readIndex()), deckId]);
  return deck;
}

export async function removeOfflineDeck(deckId: string): Promise<void> {
  await storage.remove(deckKey(deckId));
  await writeIndex((await readIndex()).filter((id) => id !== deckId));
}

export async function getOfflineDeck(deckId: string): Promise<DeckDetail | null> {
  return storage.readData<DeckDetail>(deckKey(deckId));
}

export async function isDeckSaved(deckId: string): Promise<boolean> {
  return (await readIndex()).includes(deckId);
}

/** The saved decks, with age and size, for the Settings screen. */
export async function listSavedDecks(): Promise<SavedDeck[]> {
  const ids = await readIndex();
  const decks: SavedDeck[] = [];

  for (const id of ids) {
    const entry = await storage.read<DeckDetail>(deckKey(id));
    // An id in the index with no payload means a partial write; drop it.
    if (!entry) continue;
    decks.push({
      id,
      title: entry.data.title,
      savedAt: entry.savedAt,
      bytes: await storage.sizeOf(deckKey(id)),
    });
  }
  return decks;
}

/**
 * Every deck usable offline right now — the saved ones, plus anything the deck
 * list happens to remember. Used to build the reader's dictionary.
 */
export async function offlineDecks(): Promise<DeckDetail[]> {
  const ids = await readIndex();
  const decks = await Promise.all(ids.map((id) => getOfflineDeck(id)));
  return decks.filter((deck): deck is DeckDetail => deck !== null);
}

/** The last deck list we saw, so the home screen is not empty offline. */
export async function cachedDeckList(): Promise<DeckMeta[] | null> {
  return storage.readData<DeckMeta[]>(DECK_LIST_KEY);
}

export async function clearAll(): Promise<void> {
  await storage.clearAll();
}
