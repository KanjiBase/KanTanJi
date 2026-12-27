import type { FoundWord } from '../lib/words';
import { cached } from '../offline/cached';
import type { RubySegment } from '../types';
import { apiRequest } from './client';

export type WordLookup = { words: FoundWord[]; readings: { reading: string; tango: string }[] };

/** What KanjiBase has for a word, and how a dictionary reads it. */
export function lookUpWord(query: string, signal?: AbortSignal): Promise<WordLookup> {
  return apiRequest<WordLookup>(`/words/lookup?q=${encodeURIComponent(query)}`, { signal });
}

/** A word of the learner's that KanjiBase lacked when it was added. */
export type WordPairing = {
  vocab_id: string;
  deck_id: string;
  deck_title: string;
  surface: string;
  reading: string;
  segments: RubySegment[];
  meanings: Record<string, string>;
  /** `accepted`: KanjiBase has it now, as `theirs`. `rejected`: it can still be linked by hand. */
  state: 'waiting' | 'accepted' | 'rejected';
  theirs: FoundWord | null;
};

export type WordPairings = {
  /** Whether this server suggests words to KanjiBase at all. */
  can_propose: boolean;
  words: WordPairing[];
};

export function fetchPairings(): Promise<WordPairings> {
  return cached('words/pairings', () => apiRequest<WordPairings>('/words/pairings'));
}

/** Link a word to KanjiBase's; `null` leaves it as it is, and ends the asking. */
export function pairWord(wordId: string, entityId: string | null, choice: 'replace' | 'keep' = 'keep'): Promise<void> {
  return apiRequest<void>(`/words/${wordId}/pair`, {
    method: 'POST',
    body: { kb_entity_id: entityId, kb_choice: choice },
  });
}

/** Correct a word of a deck of the learner's own: its text with furigana, and its meaning in one language. */
export function editWord(wordId: string, edit: { tango: string; meaning: string; language: string }): Promise<void> {
  return apiRequest<void>(`/words/${wordId}`, { method: 'PATCH', body: edit });
}
