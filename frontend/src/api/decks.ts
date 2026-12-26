import type { CopyDecision, CopyFound } from '../lib/deckCopies';
import { DECK_LIST_KEY, deckKey } from '../offline/cache';
import { cached } from '../offline/cached';
import * as storage from '../offline/storage';
import type { CustomDeck, CustomLesson, DeckDetail, DeckMeta, SourcePick } from '../types';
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
  const store = storage.currentStore();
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
      await storage.write(key, answer.data, answer.etag, store);
      return answer.data;
    }
    // A 304 for a copy we no longer have: ask again, unconditionally.
    const fresh = await apiRequest<DeckDetail>(`/decks/${encodeURIComponent(deckId)}`, { signal });
    await storage.write(key, fresh, null, store);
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
  /** Its own lessons, replacing those it had; left out, they are kept. */
  lessons?: CustomLesson[];
};

export function createCustomDeck(input: DeckSelectionInput): Promise<CustomDeck> {
  return apiRequest<CustomDeck>('/decks/custom', {
    method: 'POST',
    body: { title: input.title, sources: input.sources, lessons: input.lessons },
  });
}

/** Rename it, and replace its sources and what it takes from each (and its lessons, if given). */
export function updateCustomDeck(deckId: string, input: DeckSelectionInput): Promise<CustomDeck> {
  return apiRequest<CustomDeck>(`/decks/custom/${encodeURIComponent(deckId)}`, {
    method: 'PATCH',
    body: { title: input.title, sources: input.sources, lessons: input.lessons },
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
  /** The deck's lessons, when `entries` refer to them by key (the import page). */
  lessons?: LessonInput[];
};

/** A lesson as the editors send it: an existing lesson's key, or a new one's made up by the page. */
export type LessonInput = { key: string; name: string };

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
  /** A deck opened in the editor: it keeps no readings / meaning of its own and follows KanjiBase's. */
  kanjibase_readings?: boolean;
  kanjibase_meaning?: boolean;
  /** The key of the kanji's lesson (in a file, the lesson's name). */
  lesson?: string;
  /**
   * `id`: the word's row, for a deck opened in the editor. `meanings`: per
   * language, beside `imi`. `lesson`: a word without kanji's own lesson.
   */
  vocab: {
    id?: string;
    tango: string;
    imi: string;
    labels?: string[];
    meanings?: Record<string, string>;
    lesson?: string;
    /** In the editor: the KanjiBase word it is linked to. */
    kb_entity_id?: string;
  }[];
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
  /** The lessons the file names, in order; `key` is how its entries refer to each. */
  lessons?: LessonInput[];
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
      ...(input.lessons ? { lessons: input.lessons } : {}),
    },
  });
}

/**
 * What KanjiBase (the library) has for kanji typed into an editor. `words`
 * are the deck's words (with furigana), so KanjiBase's words it already has
 * are not offered. A kanji the library lacks is not in the answer.
 */
export async function lookupLibraryKanji(kanji: string[], words: string[]): Promise<KanjiMatch[]> {
  const result = await apiRequest<{ matches: KanjiMatch[] }>('/decks/library/lookup', {
    method: 'POST',
    body: { kanji, words },
  });
  return result.matches;
}

/** One of your own imported decks, opened in the deck editor. */
export type DeckEditorDocument = {
  deck: DeckMeta;
  /** The import's document shape, with each word's `id` and what follows KanjiBase. */
  document: DocumentEntry[];
  matches: KanjiMatch[];
  unchanged_count: number;
  language: string;
  /** The deck's lessons, in order. */
  lessons: LessonInput[];
};

export function openDeckEditor(deckId: string, signal?: AbortSignal): Promise<DeckEditorDocument> {
  return apiRequest<DeckEditorDocument>(`/decks/${encodeURIComponent(deckId)}/editor`, { signal });
}

/** Words added, changed and removed, and kanji whose data or lesson changed. */
export type SavedDeckContent = {
  deck: DeckMeta;
  added: number;
  updated: number;
  removed: number;
  kanji?: number;
};

/**
 * Saves the editor's document over the deck, in place: a word sent with its
 * `id` keeps it, one without is added, and anything left out is deleted.
 */
export function saveDeckContent(
  deckId: string,
  input: {
    title?: string;
    entries: DocumentEntry[];
    kanjibase: KanjiChoice[];
    lessons: LessonInput[];
    /** The words the editor opened with: only those are deleted by being left out. */
    openedWords: string[];
  },
): Promise<SavedDeckContent> {
  return apiRequest<SavedDeckContent>(`/decks/${encodeURIComponent(deckId)}/content`, {
    method: 'PUT',
    body: {
      title: input.title ?? null,
      entries: input.entries,
      kanjibase: input.kanjibase,
      lessons: input.lessons,
      opened_words: input.openedWords,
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
/** What deleting one of your decks would affect: asked before the confirmation. */
/** What becomes of the lessons of merged decks: they stay, each deck is one, or there are none. */
export type MergeParts = 'keep' | 'decks' | 'none';

/** Own imported decks into the first of them; the others are gone. */
export function mergeDecks(deckIds: string[], title: string, parts: MergeParts): Promise<{ deck_id: string }> {
  return apiRequest('/decks/merge', { method: 'POST', body: { deck_ids: deckIds, title, parts } });
}

/** `toDeck` null makes a new deck called `newTitle`. */
export type WordMove = { toDeck: string | null; newTitle: string; lesson: string | null; copy: boolean };
/** `joined`: how many the deck had already. */
export type MovedWords = { deck_id: string; moved: number; joined: number };

export function moveWords(fromDeck: string, wordIds: string[], { toDeck, newTitle, lesson, copy }: WordMove): Promise<MovedWords> {
  return apiRequest('/decks/words/move', {
    method: 'POST',
    body: { from_deck: fromDeck, word_ids: wordIds, to_deck: toDeck, new_title: newTitle, lesson, copy_words: copy },
  });
}

/** Which decks of an order have the words of an own deck, and what differs. */
export function compareWithKanjiBase(deckId: string): Promise<CopyFound> {
  return apiRequest<CopyFound>(`/decks/${encodeURIComponent(deckId)}/kanjibase`);
}

export function replaceByKanjiBase(deckId: string, decision: CopyDecision): Promise<{ deck_ids: string[] }> {
  return apiRequest(`/decks/${encodeURIComponent(deckId)}/kanjibase`, { method: 'POST', body: decision });
}

export type DeckUsage = {
  /** Classes it is shared with. */
  classes: string[];
  /** Your own decks built from it and others: they lose its words. */
  custom_decks: string[];
  /** Your own decks built from it alone: deleted with it. */
  custom_decks_deleted: string[];
  /** Decks other people (your students) built from it: losing its words, and deleted with it. */
  others_custom_decks: number;
  others_custom_decks_deleted: number;
  /** Homework practising it. */
  homework: string[];
  /** Answers recorded on it, for the statistics. */
  answers: number;
};

export function fetchDeckUsage(deckId: string): Promise<DeckUsage> {
  return apiRequest<DeckUsage>(`/decks/${encodeURIComponent(deckId)}/usage`);
}

export function deleteDeck(deckId: string): Promise<void> {
  return apiRequest<void>(`/decks/${encodeURIComponent(deckId)}`, { method: 'DELETE' });
}

export function exportDeck(deckId: string, signal?: AbortSignal): Promise<unknown[]> {
  return apiRequest<unknown[]>(`/decks/${encodeURIComponent(deckId)}/export`, { signal });
}
