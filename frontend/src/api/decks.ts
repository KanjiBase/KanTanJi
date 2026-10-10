import { DECK_LIST_KEY, deckKey } from '../offline/cache';
import * as storage from '../offline/storage';
import type { CustomDeck, DeckDetail, DeckMeta } from '../types';
import { ApiError, apiRequest } from './client';

/**
 * Network first, cache second.
 *
 * Reads go to the server and the result is written through to the cache; if the
 * server cannot be reached at all, the last copy is returned instead. Doing this
 * inside the API module means every existing caller — the home screen, the deck
 * builder, the classroom screen — gets offline behaviour without changing.
 *
 * Only a *network* failure falls back. A 404 or a 403 is a real answer from the
 * server and must be reported, not papered over with stale data.
 */
async function cached<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
  try {
    const fresh = await fetcher();
    await storage.write(key, fresh);
    return fresh;
  } catch (error) {
    if (error instanceof ApiError && error.isNetworkError) {
      const fallback = await storage.readData<T>(key);
      if (fallback !== null) return fallback;
    }
    throw error;
  }
}

export async function listDecks(signal?: AbortSignal): Promise<DeckMeta[]> {
  return cached(DECK_LIST_KEY, async () => {
    const response = await apiRequest<{ decks: DeckMeta[] }>('/decks', { signal });
    return response.decks;
  });
}

export function fetchDeck(deckId: string, signal?: AbortSignal): Promise<DeckDetail> {
  return cached(deckKey(deckId), () =>
    apiRequest<DeckDetail>(`/decks/${encodeURIComponent(deckId)}`, { signal }),
  );
}

export type DeckSelectionInput = {
  title: string;
  sourceDeckId: string;
  /** Kanji whose whole vocabulary goes in. */
  kanji: string[];
  /** Individually picked words, by vocab item id. */
  vocabIds: string[];
};

export function createCustomDeck(input: DeckSelectionInput): Promise<CustomDeck> {
  return apiRequest<CustomDeck>('/decks/custom', {
    method: 'POST',
    body: {
      title: input.title,
      source_deck_id: input.sourceDeckId,
      kanji: input.kanji,
      vocab_ids: input.vocabIds,
    },
  });
}

export function updateCustomDeck(
  deckId: string,
  input: Omit<DeckSelectionInput, 'sourceDeckId'>,
): Promise<CustomDeck> {
  return apiRequest<CustomDeck>(`/decks/custom/${encodeURIComponent(deckId)}`, {
    method: 'PATCH',
    body: { title: input.title, kanji: input.kanji, vocab_ids: input.vocabIds },
  });
}

export function fetchCustomDeck(deckId: string, signal?: AbortSignal): Promise<CustomDeck> {
  return apiRequest<CustomDeck>(`/decks/custom/${encodeURIComponent(deckId)}`, { signal });
}

export type ImportDeckInput = {
  /** Addresses a library deck; ignored for a personal import. */
  slug: string;
  title?: string;
  /** The deck document: `[{ kanji, kunyomi, onyomi, vocab }, …]`. */
  entries: unknown[];
  /** Administrators only — publish to the shared library instead of your own decks. */
  asLibrary?: boolean;
};

export type ImportedDeck = {
  deck: DeckMeta;
  imported_kanji: number;
  imported_vocab: number;
};

export function importDeck(input: ImportDeckInput): Promise<ImportedDeck> {
  return apiRequest<ImportedDeck>('/decks/import', {
    method: 'POST',
    body: {
      slug: input.slug,
      title: input.title ?? null,
      entries: input.entries,
      as_library: input.asLibrary ?? false,
    },
  });
}

/** Deletes any deck you own — imported or custom. */
export function deleteDeck(deckId: string): Promise<void> {
  return apiRequest<void>(`/decks/${encodeURIComponent(deckId)}`, { method: 'DELETE' });
}

export function exportDeck(deckId: string, signal?: AbortSignal): Promise<unknown[]> {
  return apiRequest<unknown[]>(`/decks/${encodeURIComponent(deckId)}/export`, { signal });
}
