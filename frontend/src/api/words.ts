import type { FoundWord } from '../lib/words';
import { apiRequest } from './client';

export type WordLookup = { words: FoundWord[]; readings: { reading: string; tango: string }[] };

/** What KanjiBase has for a word, and how a dictionary reads it. */
export function lookUpWord(query: string, signal?: AbortSignal): Promise<WordLookup> {
  return apiRequest<WordLookup>(`/words/lookup?q=${encodeURIComponent(query)}`, { signal });
}
