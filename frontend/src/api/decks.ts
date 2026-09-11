import type { CustomDeck, DeckDetail, DeckMeta } from '../types';
import { apiRequest } from './client';

export async function listDecks(signal?: AbortSignal): Promise<DeckMeta[]> {
  const response = await apiRequest<{ decks: DeckMeta[] }>('/decks', { signal });
  return response.decks;
}

export function fetchDeck(deckId: string, signal?: AbortSignal): Promise<DeckDetail> {
  return apiRequest<DeckDetail>(`/decks/${encodeURIComponent(deckId)}`, { signal });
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

/** Deletes any deck you own — imported or custom. */
export function deleteDeck(deckId: string): Promise<void> {
  return apiRequest<void>(`/decks/${encodeURIComponent(deckId)}`, { method: 'DELETE' });
}

export function exportDeck(deckId: string, signal?: AbortSignal): Promise<unknown[]> {
  return apiRequest<unknown[]>(`/decks/${encodeURIComponent(deckId)}/export`, { signal });
}
