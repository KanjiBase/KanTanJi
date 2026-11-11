import type { DocumentEntry, ExtraWord, KanjiChoice, KanjiMatch } from '../api/decks';

/**
 * The deck being imported, as the learner edits it on the import page.
 *
 * Built from the server's reading of the file (its clean `document` and the
 * KanjiBase `matches`), edited in place, and turned back into the two things
 * the import takes: the deck document, and what to take from KanjiBase.
 * Pure functions, so the page holds nothing but this state.
 */

export type DraftWord = { id: string; tango: string; imi: string };

export type Draft = {
  id: string;
  /** The kanji; `''` for the words written without kanji. */
  kanji: string;
  /** Readings as typed: comma-separated, like the deck format. */
  onyomi: string;
  kunyomi: string;
  /** The kanji's meaning in the library's primary language. */
  imi: string;
  /** Meanings per language, when the file gave them that way. */
  meanings: Record<string, string>;
  words: DraftWord[];
  /** Not imported at all. */
  leftOut: boolean;
  /** Matched kanji only: follow KanjiBase's readings / meaning instead of keeping the fields. */
  kbReadings: boolean;
  kbMeaning: boolean;
  /** KanjiBase ids of its words to copy in. */
  kbWords: string[];
};

let counter = 0;
const nextId = () => `d${(counter += 1)}`;

export const joinReadings = (values: string[]) => values.join(', ');
const splitReadings = (value: string) =>
  value
    .split(/[,、，]/)
    .map((part) => part.trim())
    .filter(Boolean);

/**
 * Drafts from the server's reading of the file.
 *
 * A matched kanji follows KanjiBase's readings and meaning where the file's
 * are the same or missing (nothing is lost, and the deck keeps up with
 * KanjiBase), and keeps the file's own where they differ. No KanjiBase word is
 * added until the learner asks.
 */
export function draftsFrom(document: DocumentEntry[], matches: KanjiMatch[]): Draft[] {
  const byKanji = new Map(matches.map((match) => [match.kanji, match]));
  return document.map((entry) => {
    const match = entry.kanji ? byKanji.get(entry.kanji) : undefined;
    return {
      id: nextId(),
      kanji: entry.kanji,
      onyomi: joinReadings(entry.onyomi ?? []),
      kunyomi: joinReadings(entry.kunyomi ?? []),
      imi: entry.imi ?? '',
      meanings: { ...(entry.meanings ?? {}) },
      words: entry.vocab.map((word) => ({ id: nextId(), tango: word.tango, imi: word.imi })),
      leftOut: false,
      kbReadings: match ? !match.readings_differ : false,
      kbMeaning: match ? !match.meaning_differs : false,
      kbWords: [],
    };
  });
}

/** The deck document to import: what is left in, as edited. */
export function draftsToDocument(drafts: Draft[], language: string): DocumentEntry[] {
  return drafts
    .filter((draft) => !draft.leftOut)
    .map((draft) => {
      const vocab = draft.words
        .map((word) => ({ tango: word.tango.trim(), imi: word.imi.trim() }))
        .filter((word) => word.tango && word.imi);
      if (!draft.kanji) return { kanji: '', vocab };
      const imi = draft.imi.trim();
      // Per-language meanings win over `imi` on the server, so an edit goes
      // into them too.
      const meanings = { ...draft.meanings };
      if (Object.keys(meanings).length) {
        if (imi) meanings[language] = imi;
        else delete meanings[language];
      }
      return {
        kanji: draft.kanji,
        onyomi: splitReadings(draft.onyomi),
        kunyomi: splitReadings(draft.kunyomi),
        imi,
        ...(Object.keys(meanings).length ? { meanings } : {}),
        vocab,
      };
    });
}

/** What to take from KanjiBase, for every matched kanji left in. */
export function draftsToChoices(drafts: Draft[], matches: KanjiMatch[]): KanjiChoice[] {
  const matched = new Set(matches.map((match) => match.kanji));
  return drafts
    .filter((draft) => !draft.leftOut && draft.kanji && matched.has(draft.kanji))
    .filter((draft) => draft.kbReadings || draft.kbMeaning || draft.kbWords.length)
    .map((draft) => ({
      kanji: draft.kanji,
      readings: draft.kbReadings,
      meaning: draft.kbMeaning,
      words: draft.kbWords,
    }));
}

/** Counts for the import button and the summary. */
export function draftTotals(drafts: Draft[]): { kanji: number; words: number } {
  let kanji = 0;
  let words = 0;
  for (const draft of drafts) {
    if (draft.leftOut) continue;
    if (draft.kanji) kanji += 1;
    words += draft.words.filter((word) => word.tango.trim() && word.imi.trim()).length;
    words += draft.kbWords.length;
  }
  return { kanji, words };
}

/** A matched kanji whose data differs from KanjiBase's, or that lacks words KanjiBase has. */
export function differs(match: KanjiMatch | undefined): boolean {
  return Boolean(match && (match.readings_differ || match.meaning_differs || match.extra_words.length));
}

export const newWord = (): DraftWord => ({ id: nextId(), tango: '', imi: '' });

export type { DocumentEntry, ExtraWord };
