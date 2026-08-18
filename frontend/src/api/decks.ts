import type { DeckMeta } from '../types';
import { apiRequest } from './client';

export async function listDecks(signal?: AbortSignal): Promise<DeckMeta[]> {
  const response = await apiRequest<{ decks: DeckMeta[] }>('/decks', { signal });
  return response.decks;
}
