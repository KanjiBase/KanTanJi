import type { KanjiMatch } from '../api/decks';
import { itemRef } from '../exercises/items';
import { isKanji } from '../offline/kana';
import type { DeckDetail } from '../types';
import {
  differs,
  hasMeaning,
  lessonOfWord,
  newDraft,
  type DeckDraft,
  type Draft,
  type DraftLesson,
  type DraftWord,
} from './importDraft';
import { meaningOf } from './meaning';
import { levelOf, type Level } from './memory';
import { byName } from './naturalOrder';
import type { Schedule } from './schedule';
import { readingOfTango, surfaceOfTango } from './words';

/**
 * What a deck holds, one row per word or per kanji: made out of a draft or a
 * deck, sorted, filtered, and changed many at a time. Pure functions, so the
 * pages with rows hold nothing but what is chosen.
 */

export type EntryRow = {
  /** The word's key in its draft or deck, or the kanji's. */
  key: string;
  /** What progress and stars name (`exercises/items.ts`); null for what is not saved yet. */
  ref: string | null;
  /** The word or kanji as written. */
  title: string;
  reading: string;
  meaning: string;
  /** Of a word: the kanji it is listed under. */
  kanji: string;
  tags: string[];
  part: string;
  /** Where that part is in the deck; after all of them without one. */
  partPlace: number;
  /** How firmly it is known, null when it was never practised, and when that was. */
  level: Level | null;
  lastAt: string | null;
  /** It is KanjiBase's; of a kanji, that KanjiBase has it. */
  kanjibase: boolean;
  /** Something is missing, or differs from KanjiBase. */
  flagged: boolean;
  /** Left out of the deck. */
  out: boolean;
};

type Knowledge = ReadonlyMap<string, { level: Level; lastAt: string }>;

/** How firmly each item is known, in the skill it is known best in, and when it was last practised. */
export function knowledgeOf(schedule: Schedule | null): Knowledge {
  const known = new Map<string, { level: Level; lastAt: string }>();
  for (const { item, stability, last_reviewed_at } of schedule?.states ?? []) {
    const before = known.get(item);
    const level = levelOf(stability);
    known.set(item, {
      level: before && before.level > level ? before.level : level,
      lastAt: before && before.lastAt > last_reviewed_at ? before.lastAt : last_reviewed_at,
    });
  }
  return known;
}

const knownAs = (ref: string | null, known: Knowledge) => {
  const what = ref ? known.get(ref) : undefined;
  return { ref, level: what?.level ?? null, lastAt: what?.lastAt ?? null };
};

/** A lesson's name as shown: one without a name goes by its number. */
export const partName = (lessons: readonly DraftLesson[], key: string | null | undefined): string => {
  const at = lessons.findIndex((lesson) => lesson.key === key);
  return at < 0 ? '' : lessons[at].name.trim() || String(at + 1);
};
const placed = (lessons: readonly DraftLesson[], key: string | null | undefined) => {
  const at = lessons.findIndex((lesson) => lesson.key === key);
  return { part: partName(lessons, key), partPlace: at < 0 ? lessons.length : at };
};

const inOneOf = (imi: string, meanings: Record<string, string>, second: string | null) =>
  imi.trim() || (second && meanings[second]?.trim()) || Object.values(meanings).find((text) => text.trim()) || '';

export function draftWordRows({ drafts, lessons }: DeckDraft, known: Knowledge, second: string | null = null): EntryRow[] {
  return drafts
    .filter((draft) => !draft.leftOut)
    .flatMap((draft) =>
      draft.words.map((word) => ({
        key: word.id,
        ...knownAs(word.serverId ? `word:${word.kbId ?? word.serverId}` : null, known),
        title: surfaceOfTango(word.tango),
        reading: readingOfTango(word.tango),
        meaning: inOneOf(word.imi, word.meanings, second),
        kanji: draft.kanji,
        tags: word.labels,
        ...placed(lessons, lessonOfWord(draft, word)),
        kanjibase: Boolean(word.kbId),
        flagged: !word.tango.trim() || !hasMeaning(word),
        out: false,
      })),
    );
}

export function draftKanjiRows({ drafts, lessons }: DeckDraft, matches: ReadonlyMap<string, KanjiMatch>, known: Knowledge): EntryRow[] {
  return drafts
    .filter((draft) => draft.kanji)
    .map((draft) => {
      const match = matches.get(draft.kanji);
      const theirs = match?.library;
      const meaning = match && draft.kbMeaning ? '' : inOneOf(draft.imi, draft.meanings, null);
      const readings = match && draft.kbReadings ? '' : [draft.onyomi, draft.kunyomi].filter((text) => text.trim()).join(', ');
      return {
        key: draft.id,
        ...knownAs(`kanji:${draft.kanji}`, known),
        title: draft.kanji,
        // What the deck leaves empty is KanjiBase's.
        reading: readings || [...(theirs?.onyomi ?? []), ...(theirs?.kunyomi ?? [])].join(', '),
        meaning: meaning || Object.values(theirs?.meanings ?? {})[0] || '',
        kanji: draft.words.map((word) => surfaceOfTango(word.tango)).join(' '),
        tags: [],
        ...placed(lessons, draft.lesson),
        kanjibase: Boolean(match),
        flagged: differs(match),
        out: draft.leftOut,
      };
    });
}

/** A deck to look at, or one lesson of it. */
export function deckRows(deck: DeckDetail, lesson: string | null, language: string | null, known: Knowledge): { words: EntryRow[]; kanji: EntryRow[] } {
  const lessons = (deck.lessons ?? []).map(({ key, name }) => ({ key, name }));
  const there = (key: string | null | undefined) => lesson === null || key === lesson;
  return {
    words: deck.entries.flatMap((entry) =>
      entry.vocab
        .filter((word) => there(entry.kana ? word.lesson : entry.lesson))
        .map((word) => ({
          key: word.id,
          ...knownAs(itemRef(word), known),
          title: word.surface,
          reading: word.reading,
          meaning: meaningOf(word, language) ?? '',
          kanji: entry.kana ? '' : entry.kanji,
          tags: word.labels ?? [],
          ...placed(lessons, entry.kana ? word.lesson : entry.lesson),
          kanjibase: Boolean(word.kb_entity_id),
          flagged: false,
          out: false,
        })),
    ),
    kanji: deck.entries
      .filter((entry) => !entry.kana && there(entry.lesson))
      .map((entry) => ({
        key: entry.kanji,
        ...knownAs(`kanji:${entry.kanji}`, known),
        title: entry.kanji,
        reading: [...entry.onyomi, ...entry.kunyomi].join(', '),
        meaning: (language && entry.meanings?.[language]) || Object.values(entry.meanings ?? {})[0] || '',
        kanji: entry.vocab.map((word) => word.surface).join(' '),
        tags: [],
        ...placed(lessons, entry.lesson),
        kanjibase: false,
        flagged: false,
        out: false,
      })),
  };
}

/** `place`: as the deck has them. */
export type SortBy = 'place' | 'title' | 'reading' | 'meaning' | 'tags' | 'part' | 'level' | 'last';
export type Sorting = { by: SortBy; down: boolean };

/** Rows that have nothing to sort by go last, whichever way it goes. */
export function sortRows(rows: readonly EntryRow[], { by, down }: Sorting): EntryRow[] {
  if (by === 'place') return down ? [...rows].reverse() : [...rows];
  const text = (row: EntryRow): string =>
    by === 'title' ? row.title : by === 'reading' ? row.reading : by === 'meaning' ? row.meaning : by === 'tags' ? row.tags.join(' ') : row.lastAt ?? '';
  const missing = (row: EntryRow) => (by === 'part' ? !row.part : by === 'level' ? row.level === null : text(row) === '');
  const compare = (a: EntryRow, b: EntryRow) =>
    by === 'part'
      ? a.partPlace - b.partPlace
      : by === 'level'
        ? a.level! - b.level!
        : by === 'last'
          ? Date.parse(a.lastAt!) - Date.parse(b.lastAt!)
          : byName(text(a), text(b));
  return [...rows].sort((a, b) => Number(missing(a)) - Number(missing(b)) || (missing(a) ? 0 : compare(a, b) * (down ? -1 : 1)));
}

export type RowFilter = 'all' | 'kanjibase' | 'mine' | 'flagged' | 'new';

export function filterRows(rows: readonly EntryRow[], query: string, filter: RowFilter, tagName: (tag: string) => string): EntryRow[] {
  const needle = query.trim().toLocaleLowerCase();
  const texts = (row: EntryRow) => [row.title, row.reading, row.meaning, row.kanji, row.part, ...row.tags, ...row.tags.map(tagName)];
  return rows.filter(
    (row) =>
      (filter === 'all' ||
        (filter === 'kanjibase' && row.kanjibase) ||
        (filter === 'mine' && !row.kanjibase) ||
        (filter === 'flagged' && row.flagged) ||
        (filter === 'new' && row.level === null)) &&
      (!needle || texts(row).some((text) => text.toLocaleLowerCase().includes(needle))),
  );
}

// -- changing many at once -----------------------------------------------------
type Ids = ReadonlySet<string>;

const changeWords = (value: DeckDraft, ids: Ids, change: (word: DraftWord) => DraftWord): DeckDraft => ({
  ...value,
  drafts: value.drafts.map((draft) =>
    draft.words.some((word) => ids.has(word.id)) ? { ...draft, words: draft.words.map((word) => (ids.has(word.id) ? change(word) : word)) } : draft,
  ),
});

export const changeWord = (value: DeckDraft, id: string, patch: Partial<DraftWord>): DeckDraft =>
  changeWords(value, new Set([id]), (word) => ({ ...word, ...patch }));

/** A kanji none of whose words are left goes with them; one that had none stays. */
export const removeWords = (value: DeckDraft, ids: Ids): DeckDraft => ({
  ...value,
  drafts: value.drafts.flatMap((draft) => {
    const words = draft.words.filter((word) => !ids.has(word.id));
    if (words.length === draft.words.length) return [draft];
    return words.length || draft.kbWords.length ? [{ ...draft, words }] : [];
  }),
});

export const tagWords = (value: DeckDraft, ids: Ids, add: readonly string[], take: readonly string[]): DeckDraft =>
  changeWords(value, ids, (word) => ({
    ...word,
    labels: [...new Set([...word.labels.filter((tag) => !take.includes(tag)), ...add])],
  }));

/** Words with kanji go with their kanji, so its other words go too. */
export const putWords = (value: DeckDraft, ids: Ids, lesson: string | null): DeckDraft => ({
  ...value,
  drafts: value.drafts.map((draft) => {
    if (!draft.words.some((word) => ids.has(word.id))) return draft;
    if (draft.kanji) return { ...draft, lesson };
    return { ...draft, words: draft.words.map((word) => (ids.has(word.id) ? { ...word, lesson } : word)) };
  }),
});

export const changeDrafts = (value: DeckDraft, ids: Ids, change: (draft: Draft) => Draft): DeckDraft => ({
  ...value,
  drafts: value.drafts.map((draft) => (ids.has(draft.id) ? change(draft) : draft)),
});

/** The kanji a new word needs a section for: none when the deck has one of its kanji. */
export function missingKanji({ drafts }: DeckDraft, tango: string): string | null {
  const characters = [...surfaceOfTango(tango)].filter(isKanji);
  return characters.length === 0 || characters.some((kanji) => drafts.some((draft) => draft.kanji === kanji)) ? null : characters[0];
}

/** Adds a word under the first of its kanji the deck has, else under a new one; without kanji, among those without. */
export function addWord(value: DeckDraft, word: DraftWord, found: KanjiMatch[] = []): DeckDraft {
  const characters = [...surfaceOfTango(word.tango)].filter(isKanji);
  const home = characters.find((kanji) => value.drafts.some((draft) => draft.kanji === kanji)) ?? characters[0] ?? '';
  const has = value.drafts.some((draft) => draft.kanji === home);
  if (has) {
    return {
      ...value,
      drafts: value.drafts.map((draft) =>
        draft.kanji === home ? { ...draft, leftOut: false, words: [...draft.words, home ? { ...word, lesson: null } : word] } : draft,
      ),
    };
  }
  const section: Draft = {
    ...newDraft(home, word.lesson, found.some((match) => match.kanji === home)),
    words: [home ? { ...word, lesson: null } : word],
  };
  const withKanji = value.drafts.filter((draft) => draft.kanji);
  const kana = value.drafts.filter((draft) => !draft.kanji);
  return { ...value, drafts: home ? [...withKanji, section, ...kana] : [...withKanji, section], found: [...value.found, ...found] };
}
