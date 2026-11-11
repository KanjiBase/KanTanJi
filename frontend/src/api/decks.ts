import { DECK_LIST_KEY, deckKey } from '../offline/cache';
import { cached } from '../offline/cached';
import * as storage from '../offline/storage';
import type { CustomDeck, DeckDetail, DeckMeta, SourcePick } from '../types';
import { ApiError, apiConditionalGet, apiRequest } from './client';

export async function listDecks(signal?: AbortSignal): Promise<DeckMeta[]> {
  return cached(DECK_LIST_KEY, async () => {
    const response = await apiRequest<{ decks: DeckMeta[] }>('/decks', { signal });
    return response.decks;
  });
}

/**
 * One deck in full, refreshing the copy on the device.
 *
 * Asks with the ETag of the local copy, so an unchanged deck costs an empty 304
 * instead of the whole thing again. Falls back to the local copy when the
 * server cannot be reached at all, like every other read.
 */
export async function fetchDeck(deckId: string, signal?: AbortSignal): Promise<DeckDetail> {
  const key = deckKey(deckId);
  const local = await storage.read<DeckDetail>(key);
  try {
    const answer = await apiConditionalGet<DeckDetail>(
      `/decks/${encodeURIComponent(deckId)}`,
      local?.etag ?? null,
      signal,
    );
    if (!answer.changed && local) return local.data;
    if (answer.changed) {
      await storage.write(key, answer.data, answer.etag);
      return answer.data;
    }
    // A 304 for a copy we no longer have: ask again, unconditionally.
    const fresh = await apiRequest<DeckDetail>(`/decks/${encodeURIComponent(deckId)}`, { signal });
    await storage.write(key, fresh);
    return fresh;
  } catch (error) {
    if (error instanceof ApiError && error.isNetworkError && local) return local.data;
    throw error;
  }
}

export type DeckSelectionInput = {
  title: string;
  /** Every deck it is built from, in order, with what it takes from each. */
  sources: SourcePick[];
};

export function createCustomDeck(input: DeckSelectionInput): Promise<CustomDeck> {
  return apiRequest<CustomDeck>('/decks/custom', {
    method: 'POST',
    body: { title: input.title, sources: input.sources },
  });
}

/** Rename it, and replace its sources and what it takes from each. */
export function updateCustomDeck(deckId: string, input: DeckSelectionInput): Promise<CustomDeck> {
  return apiRequest<CustomDeck>(`/decks/custom/${encodeURIComponent(deckId)}`, {
    method: 'PATCH',
    body: { title: input.title, sources: input.sources },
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
  /** What to take from KanjiBase for kanji the library also teaches. */
  kanjibase?: KanjiChoice[];
};

/** What to take from KanjiBase (the library) for one imported kanji. */
export type KanjiChoice = {
  kanji: string;
  readings: boolean;
  meaning: boolean;
  /** Every missing word (`true`), or these KanjiBase ids. */
  words: boolean | string[];
};

/** A KanjiBase word for a kanji that the file does not have. */
export type ExtraWord = {
  kb_entity_id: string;
  tango: string;
  surface: string;
  reading: string;
  imi: string;
  meanings?: Record<string, string>;
  labels?: string[];
};

/** One entry of a deck document, in the clean shape the import preview returns. */
export type DocumentEntry = {
  kanji: string;
  onyomi?: string[];
  kunyomi?: string[];
  imi?: string;
  meanings?: Record<string, string>;
  vocab: { tango: string; imi: string }[];
};

/** An imported kanji the library also teaches, and how the two compare. */
export type KanjiMatch = {
  kanji: string;
  courses: string[];
  library: { kunyomi: string[]; onyomi: string[]; meanings: Record<string, string> };
  file: { kunyomi: string[]; onyomi: string[]; meaning: string };
  readings_differ: boolean;
  meaning_differs: boolean;
  extra_words: ExtraWord[];
};

/** A file read by the server: the deck document, problems, and KanjiBase matches. */
export type ImportPreview = CsvDeck & {
  kana_word_count?: number;
  matches: KanjiMatch[];
  /** How many of `matches` have the same data and nothing new. */
  unchanged_count: number;
  /** The deck as the server read it, in one clean shape, for editing before the import. */
  document?: DocumentEntry[];
  /** The library's primary language: the one each kanji's `imi` is in. */
  language?: string;
};

/**
 * Reads a deck file — a CSV sheet's text, or a JSON document — and compares
 * its kanji with the library. Nothing is saved.
 */
export function previewImport(
  input: { format: 'csv'; text: string } | { format: 'json'; entries: unknown[] },
  signal?: AbortSignal,
): Promise<ImportPreview> {
  return apiRequest<ImportPreview>('/decks/import/preview', { method: 'POST', body: input, signal });
}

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
      kanjibase: input.kanjibase ?? [],
    },
  });
}

export type CsvIssue = {
  /** The spreadsheet row, from 1; 0 for a note about the whole sheet. */
  row: number;
  severity: 'error' | 'warning' | 'info';
  message: string;
};

export type CsvDeck = {
  /** The deck document, ready for `importDeck`. */
  entries: unknown[];
  kanji_count: number;
  word_count: number;
  /** The first problems found; `issue_count` says how many there were. */
  issues: CsvIssue[];
  issue_count: number;
};

/**
 * Reads a sheet in the original spreadsheet format (exported from Excel as
 * CSV) into a deck document. Nothing is saved; import the result with
 * `importDeck`, exactly as a JSON file would be.
 */
export function readCsvDeck(text: string, signal?: AbortSignal): Promise<CsvDeck> {
  return apiRequest<CsvDeck>('/decks/import/csv', { method: 'POST', body: { text }, signal });
}

/** Deletes any deck you own — imported or custom. */
export function deleteDeck(deckId: string): Promise<void> {
  return apiRequest<void>(`/decks/${encodeURIComponent(deckId)}`, { method: 'DELETE' });
}

export function exportDeck(deckId: string, signal?: AbortSignal): Promise<unknown[]> {
  return apiRequest<unknown[]>(`/decks/${encodeURIComponent(deckId)}/export`, { signal });
}
