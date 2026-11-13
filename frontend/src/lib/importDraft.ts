import type { DocumentEntry, ExtraWord, KanjiChoice, KanjiMatch, LessonInput } from '../api/decks';

/**
 * A deck being imported or edited, as the learner changes it.
 *
 * Built from the server's document (an import's preview, or one of the
 * learner's decks opened in the deck editor) and the KanjiBase `matches`,
 * edited in place, and turned back into what the server takes: the deck
 * document, its lessons, and what to take from KanjiBase. Pure functions, so
 * the pages hold nothing but this state.
 */

export type DraftWord = {
  /** A key for the page. */
  id: string;
  /** The word's row id, for a deck opened in the editor: saving updates that row. */
  serverId?: string;
  tango: string;
  /** The meaning in the library's primary language. */
  imi: string;
  /** Meanings in the other languages (the primary one is `imi`). */
  meanings: Record<string, string>;
  /** Its tags: KanjiBase's labels or the deck's own. */
  labels: string[];
  /** A word without kanji's own lesson (a key of `DeckDraft.lessons`); kanji words follow their kanji. */
  lesson: string | null;
};

export type Draft = {
  id: string;
  /** The kanji; `''` for the words written without kanji. */
  kanji: string;
  /** Readings as typed: comma-separated, like the deck format. */
  onyomi: string;
  kunyomi: string;
  /** The kanji's meaning in the library's primary language. */
  imi: string;
  /** Meanings in the other languages (the primary one is `imi`). */
  meanings: Record<string, string>;
  words: DraftWord[];
  /** Not imported at all. */
  leftOut: boolean;
  /** Matched kanji only: follow KanjiBase's readings / meaning instead of keeping the fields. */
  kbReadings: boolean;
  kbMeaning: boolean;
  /** KanjiBase ids of its words to copy in. */
  kbWords: string[];
  /** The kanji's lesson: a key of `DeckDraft.lessons`. */
  lesson: string | null;
};

/** A lesson as the page edits it: an existing lesson's key, or a new one's made up here. */
export type DraftLesson = { key: string; name: string };

/** Everything the editor changes: the sections, the lessons, and kanji looked up in KanjiBase since. */
export type DeckDraft = {
  drafts: Draft[];
  lessons: DraftLesson[];
  /** KanjiBase's data for kanji added by hand, looked up when they were added. */
  found: KanjiMatch[];
};

/** The languages a meaning can be given in, the library's primary one first. */
export const MEANING_LANGUAGES = ['cs', 'en'] as const;

/** The other meaning language than the library's primary one. */
export function secondLanguage(primary: string): string {
  return MEANING_LANGUAGES.find((language) => language !== primary) ?? 'en';
}

let counter = 0;
const nextId = () => `d${(counter += 1)}`;

export const joinReadings = (values: string[]) => values.join(', ');
const splitReadings = (value: string) =>
  value
    .split(/[,、，]/)
    .map((part) => part.trim())
    .filter(Boolean);

/** Per-language meanings without the primary language's (that one is `imi`) and without empty ones. */
function others(meanings: Record<string, string> | undefined, language: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(meanings ?? {})) {
    if (key !== language && value && value.trim()) out[key] = value;
  }
  return out;
}

/**
 * The editor's state from the server's document.
 *
 * For an import, a matched kanji follows KanjiBase's readings and meaning
 * where the file's are the same or missing (nothing is lost, and the deck
 * keeps up with KanjiBase), and keeps the file's own where they differ. A deck
 * opened in the editor says itself which it does (`kanjibase_readings`,
 * `kanjibase_meaning`). No KanjiBase word is added until the learner asks.
 */
export function deckDraftFrom(
  document: DocumentEntry[],
  matches: KanjiMatch[],
  lessons: LessonInput[] = [],
  language = 'cs',
): DeckDraft {
  const byKanji = new Map(matches.map((match) => [match.kanji, match]));
  const keys = new Set(lessons.map((lesson) => lesson.key));
  const lessonOf = (key: string | undefined) => (key && keys.has(key) ? key : null);
  const drafts = document.map((entry): Draft => {
    const match = entry.kanji ? byKanji.get(entry.kanji) : undefined;
    return {
      id: nextId(),
      kanji: entry.kanji,
      onyomi: joinReadings(entry.onyomi ?? []),
      kunyomi: joinReadings(entry.kunyomi ?? []),
      imi: entry.imi ?? '',
      meanings: others(entry.meanings, language),
      words: entry.vocab.map((word) => ({
        id: nextId(),
        serverId: word.id,
        tango: word.tango,
        imi: word.meanings?.[language] || word.imi,
        meanings: others(word.meanings, language),
        labels: [...(word.labels ?? [])],
        lesson: entry.kanji ? null : lessonOf(word.lesson),
      })),
      leftOut: false,
      kbReadings: match ? (entry.kanjibase_readings ?? !match.readings_differ) : false,
      kbMeaning: match ? (entry.kanjibase_meaning ?? !match.meaning_differs) : false,
      kbWords: [],
      lesson: entry.kanji ? lessonOf(entry.lesson) : null,
    };
  });
  return { drafts, lessons: lessons.map((lesson) => ({ ...lesson })), found: [] };
}

/** Per-language meanings to send: the primary one from `imi`, the others as typed. */
function meaningsOut(imi: string, meanings: Record<string, string>, language: string): Record<string, string> {
  const out: Record<string, string> = {};
  if (imi) out[language] = imi;
  for (const [key, value] of Object.entries(meanings)) {
    if (key !== language && value.trim()) out[key] = value.trim();
  }
  return out;
}

/** The deck document to import or save: what is left in, as edited. */
export function draftsToDocument(drafts: Draft[], language: string): DocumentEntry[] {
  return drafts
    .filter((draft) => !draft.leftOut)
    .map((draft) => {
      const vocab = draft.words
        .map((word) => {
          const imi = word.imi.trim();
          const meanings = meaningsOut(imi, word.meanings, language);
          // `imi` is required: the primary language's meaning, else another one.
          const main = imi || Object.values(meanings)[0] || '';
          return {
            ...(word.serverId ? { id: word.serverId } : {}),
            tango: word.tango.trim(),
            imi: main,
            labels: word.labels,
            // Only when there is more than the primary language to say.
            ...(Object.keys(meanings).some((key) => key !== language) ? { meanings } : {}),
            ...(!draft.kanji && word.lesson ? { lesson: word.lesson } : {}),
          };
        })
        .filter((word) => word.tango && word.imi);
      if (!draft.kanji) return { kanji: '', vocab };
      const imi = draft.imi.trim();
      const meanings = meaningsOut(imi, draft.meanings, language);
      return {
        kanji: draft.kanji,
        onyomi: splitReadings(draft.onyomi),
        kunyomi: splitReadings(draft.kunyomi),
        imi: imi || Object.values(meanings)[0] || '',
        ...(Object.keys(meanings).some((key) => key !== language) ? { meanings } : {}),
        ...(draft.lesson ? { lesson: draft.lesson } : {}),
        vocab,
      };
    });
}

/** The lessons to send: in order, each with a name (an emptied one gets its number). */
export function lessonsToInput(lessons: DraftLesson[]): LessonInput[] {
  return lessons.map((lesson, index) => ({ key: lesson.key, name: lesson.name.trim() || String(index + 1) }));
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
    words += draft.words.filter((word) => word.tango.trim() && (word.imi.trim() || hasMeaning(word))).length;
    words += draft.kbWords.length;
  }
  return { kanji, words };
}

/** A word with a meaning in some language. */
export function hasMeaning(word: Pick<DraftWord, 'imi' | 'meanings'>): boolean {
  return Boolean(word.imi.trim() || Object.values(word.meanings).some((value) => value.trim()));
}

/** A matched kanji whose data differs from KanjiBase's, or that lacks words KanjiBase has. */
export function differs(match: KanjiMatch | undefined): boolean {
  return Boolean(match && (match.readings_differ || match.meaning_differs || match.extra_words.length));
}

export const newWord = (lesson: string | null = null): DraftWord => ({
  id: nextId(),
  tango: '',
  imi: '',
  meanings: {},
  labels: [],
  lesson,
});

/**
 * A new section: a kanji typed in by hand, or the words without kanji (`''`).
 * A kanji KanjiBase has follows its readings and meaning until the learner
 * types their own.
 */
export const newDraft = (kanji: string, lesson: string | null = null, inKanjiBase = false): Draft => ({
  id: nextId(),
  kanji,
  onyomi: '',
  kunyomi: '',
  imi: '',
  meanings: {},
  words: [newWord(kanji ? null : lesson)],
  leftOut: false,
  kbReadings: inKanjiBase,
  kbMeaning: inKanjiBase,
  kbWords: [],
  lesson: kanji ? lesson : null,
});

/** A lesson added in the editor: its key is made up here, and the server gives it a real one. */
export const newLesson = (name: string): DraftLesson => ({ key: `new-${nextId()}`, name });

/** Every tag used in the drafts, for suggestions. */
export function draftTags(drafts: Draft[]): string[] {
  return [...new Set(drafts.flatMap((draft) => draft.words.flatMap((word) => word.labels)))];
}

/** Every word in the drafts, as written (with furigana), so KanjiBase does not offer them again. */
export function draftWords(drafts: Draft[]): string[] {
  return drafts.flatMap((draft) => draft.words.map((word) => word.tango.trim()).filter(Boolean));
}

/** Whether the deck has any meaning in a language other than the primary one. */
export function usesSecondLanguage(drafts: Draft[]): boolean {
  return drafts.some(
    (draft) =>
      Object.values(draft.meanings).some((value) => value.trim()) ||
      draft.words.some((word) => Object.values(word.meanings).some((value) => value.trim())),
  );
}

/** Which lesson a word is in: its own (words without kanji), else its kanji's. */
export function lessonOfWord(draft: Draft, word: DraftWord): string | null {
  return draft.kanji ? draft.lesson : word.lesson;
}

export type { DocumentEntry, ExtraWord };
