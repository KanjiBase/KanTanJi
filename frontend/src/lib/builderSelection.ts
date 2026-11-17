import type { KanjiEntry, VocabItem } from '../types';

/**
 * What goes into a custom deck, as the deck builder tracks it. Pure, so it can
 * be checked without React (`scripts/check-builder.mts`).
 *
 * Two kinds of pick are kept apart so the saved deck stays meaningful: a whole
 * section (one kanji of one source with everything it teaches, or that
 * source's words without kanji) and single words. Every action here works on
 * words — a section, a view of one (its words in one lesson, see
 * `builderLessons`), a word, a lesson — and then tidies the section up: all of
 * its words picked is stored as the whole section, some as single words, none
 * as nothing. So ticking every word by hand and ticking the section end the
 * same, and the checkboxes always behave the way they look.
 */

export type CheckState = 'checked' | 'partial' | 'unchecked';

export type Selection = {
  /** Whole sections, by `sectionKey`. */
  sections: ReadonlySet<string>;
  /** Single words, by id. */
  vocabIds: ReadonlySet<string>;
};

export const EMPTY: Selection = { sections: new Set(), vocabIds: new Set() };

/**
 * The source deck an entry comes from. Every word of a library or personal
 * deck carries that deck's id, and an entry always has at least one word.
 */
export function sourceOf(entry: KanjiEntry): string {
  return entry.vocab[0]?.deck_id ?? '';
}

/** One section of one source: the same kanji in two decks is two sections. */
export function sectionKey(deckId: string, kanji: string): string {
  return `${deckId}\u0000${kanji}`;
}

export const entryKey = (entry: KanjiEntry) => sectionKey(sourceOf(entry), entry.kanji);

/** The whole section a view belongs to; a whole section is its own. */
export type FullOf = (entry: KanjiEntry) => KanjiEntry;

export function isPicked(selection: Selection, item: VocabItem): boolean {
  return selection.sections.has(sectionKey(item.deck_id, item.kanji)) || selection.vocabIds.has(item.id);
}

/** How many of these words are picked. */
export function pickedCount(selection: Selection, entry: KanjiEntry): number {
  return entry.vocab.filter((item) => isPicked(selection, item)).length;
}

/** All of the words (checked), some (partial) or none. No words is unchecked. */
export function entriesState(selection: Selection, entries: KanjiEntry[]): CheckState {
  let total = 0;
  let picked = 0;
  for (const entry of entries) {
    total += entry.vocab.length;
    picked += pickedCount(selection, entry);
  }
  if (picked === 0) return 'unchecked';
  return picked === total ? 'checked' : 'partial';
}

/** Pick (or drop) these words of one section, then tidy the section up. */
function setWords(
  selection: Selection,
  full: KanjiEntry,
  ids: Iterable<string>,
  on: boolean,
): Selection {
  if (full.vocab.length === 0) return selection;
  const key = entryKey(full);
  const picked = new Set(full.vocab.filter((item) => isPicked(selection, item)).map((item) => item.id));
  for (const id of ids) {
    if (on) picked.add(id);
    else picked.delete(id);
  }

  const sections = new Set(selection.sections);
  const vocabIds = new Set(selection.vocabIds);
  sections.delete(key);
  for (const item of full.vocab) vocabIds.delete(item.id);
  if (picked.size === full.vocab.length) sections.add(key);
  else for (const id of picked) vocabIds.add(id);
  return { sections, vocabIds };
}

/**
 * Tick or untick several sections (or views) at once: all of their words
 * picked go out, anything less comes all the way in.
 */
export function toggleEntries(selection: Selection, entries: KanjiEntry[], fullOf: FullOf): Selection {
  const on = entriesState(selection, entries) !== 'checked';
  return entries.reduce(
    (current, entry) => setWords(current, fullOf(entry), entry.vocab.map((item) => item.id), on),
    selection,
  );
}

/** Tick or untick one word. */
export function toggleWord(selection: Selection, full: KanjiEntry, item: VocabItem): Selection {
  return setWords(selection, full, [item.id], !isPicked(selection, item));
}

/** Every section of every source, whole. */
export function selectAll(entries: KanjiEntry[]): Selection {
  return {
    sections: new Set(entries.filter((entry) => entry.vocab.length > 0).map(entryKey)),
    vocabIds: new Set(),
  };
}
