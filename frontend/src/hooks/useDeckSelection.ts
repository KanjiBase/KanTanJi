import { useCallback, useMemo, useRef, useState } from 'react';

import { isKanaEntry } from '../offline/kana';
import type { KanjiEntry, SourcePick, VocabItem } from '../types';

/**
 * The source deck an entry of a content deck comes from. Every word of a
 * library or personal deck carries that deck's id, and an entry always has
 * at least one word.
 */
export function sourceOf(entry: KanjiEntry): string {
  return entry.vocab[0]?.deck_id ?? '';
}

/** One section of one source: the same kanji in two decks is two sections. */
export function sectionKey(deckId: string, kanji: string): string {
  return `${deckId}\u0000${kanji}`;
}

const entryKey = (entry: KanjiEntry) => sectionKey(sourceOf(entry), entry.kanji);
const itemKey = (item: VocabItem) => sectionKey(item.deck_id, item.kanji);

/**
 * Tracks what goes into a custom deck, across all of its source decks.
 *
 * Two kinds of selection are kept apart so the saved deck stays meaningful:
 * a whole section (one kanji of one source, with everything it teaches, or
 * that source's kana section) and individual words. Selecting every word of
 * a section by hand collapses into "whole section", and unticking one word of
 * a whole section expands back into individual words — so the checkboxes
 * always behave the way they look.
 */
export function useDeckSelection(entries: KanjiEntry[]) {
  const [sections, setSections] = useState<Set<string>>(new Set());
  const [vocabIds, setVocabIds] = useState<Set<string>>(new Set());
  //-- Which source each saved word came from, for a source that has not
  //-- loaded (or failed to): its picks must survive a save untouched.
  const savedOwners = useRef(new Map<string, string>());

  const byKey = useMemo(() => {
    const map = new Map<string, KanjiEntry>();
    for (const entry of entries) map.set(entryKey(entry), entry);
    return map;
  }, [entries]);

  /** Start from what a saved deck takes from each source. */
  const reset = useCallback((picks: SourcePick[] = []) => {
    savedOwners.current = new Map(
      picks.flatMap((pick) => pick.vocab_ids.map((id) => [id, pick.deck_id] as [string, string])),
    );
    setSections(
      new Set(picks.flatMap((pick) => pick.kanji.map((kanji) => sectionKey(pick.deck_id, kanji)))),
    );
    setVocabIds(new Set(picks.flatMap((pick) => pick.vocab_ids)));
  }, []);

  const isKanjiSelected = useCallback(
    (entry: KanjiEntry) => sections.has(entryKey(entry)),
    [sections],
  );

  const isVocabSelected = useCallback(
    (item: VocabItem) => sections.has(itemKey(item)) || vocabIds.has(item.id),
    [sections, vocabIds],
  );

  const selectedCountFor = useCallback(
    (entry: KanjiEntry) =>
      sections.has(entryKey(entry))
        ? entry.vocab.length
        : entry.vocab.filter((item) => vocabIds.has(item.id)).length,
    [sections, vocabIds],
  );

  const toggleKanji = useCallback(
    (entry: KanjiEntry) => {
      const key = entryKey(entry);
      const ids = entry.vocab.map((item) => item.id);
      const wasWhole = sections.has(key);
      const hasSome = !wasWhole && ids.some((id) => vocabIds.has(id));

      setVocabIds((current) => {
        const next = new Set(current);
        // Either way the individual picks for this section become redundant.
        for (const id of ids) next.delete(id);
        return next;
      });
      setSections((current) => {
        const next = new Set(current);
        // A partial selection fills up; a full one clears.
        if (wasWhole) next.delete(key);
        else if (hasSome || ids.length > 0) next.add(key);
        return next;
      });
    },
    [sections, vocabIds],
  );

  const toggleVocab = useCallback(
    (entry: KanjiEntry, item: VocabItem) => {
      const key = entryKey(entry);
      if (sections.has(key)) {
        // Drop out of "whole section" mode, keeping every other word ticked.
        setSections((current) => {
          const next = new Set(current);
          next.delete(key);
          return next;
        });
        setVocabIds((current) => {
          const next = new Set(current);
          for (const other of entry.vocab) if (other.id !== item.id) next.add(other.id);
          return next;
        });
        return;
      }

      const nextVocab = new Set(vocabIds);
      if (nextVocab.has(item.id)) nextVocab.delete(item.id);
      else nextVocab.add(item.id);

      // All of them ticked by hand? Store it as the whole section instead.
      if (entry.vocab.every((other) => nextVocab.has(other.id))) {
        for (const other of entry.vocab) nextVocab.delete(other.id);
        setSections((current) => new Set(current).add(key));
      }
      setVocabIds(nextVocab);
    },
    [sections, vocabIds],
  );

  /**
   * How much of a lesson is in the deck: every kanji whole (`checked`),
   * nothing at all (`unchecked`), or anything in between (`partial`).
   */
  const lessonState = useCallback(
    (lessonEntries: KanjiEntry[]): 'checked' | 'partial' | 'unchecked' => {
      if (lessonEntries.length === 0) return 'unchecked';
      if (lessonEntries.every((entry) => sections.has(entryKey(entry)))) return 'checked';
      const touched = lessonEntries.some(
        (entry) =>
          sections.has(entryKey(entry)) || entry.vocab.some((item) => vocabIds.has(item.id)),
      );
      return touched ? 'partial' : 'unchecked';
    },
    [sections, vocabIds],
  );

  /**
   * Tick or untick a whole lesson. A lesson that is entirely in goes out;
   * anything less comes all the way in, as whole kanji — the same
   * "collapse into whole kanji" rule ticking word by word follows.
   */
  const toggleLesson = useCallback(
    (lessonEntries: KanjiEntry[]) => {
      const removing =
        lessonEntries.length > 0 && lessonEntries.every((entry) => sections.has(entryKey(entry)));
      setSections((current) => {
        const next = new Set(current);
        for (const entry of lessonEntries) {
          if (removing) next.delete(entryKey(entry));
          else next.add(entryKey(entry));
        }
        return next;
      });
      setVocabIds((current) => {
        const next = new Set(current);
        for (const entry of lessonEntries) for (const item of entry.vocab) next.delete(item.id);
        return next;
      });
    },
    [sections],
  );

  const selectAll = useCallback(() => {
    setSections(new Set(entries.map(entryKey)));
    setVocabIds(new Set());
  }, [entries]);

  const clear = useCallback(() => {
    setSections(new Set());
    setVocabIds(new Set());
  }, []);

  /** Whether anything is picked from this source. */
  const hasPicksFrom = useCallback(
    (deckId: string) =>
      [...sections].some((key) => key.startsWith(`${deckId}\u0000`)) ||
      entries.some((entry) => sourceOf(entry) === deckId && entry.vocab.some((item) => vocabIds.has(item.id))),
    [entries, sections, vocabIds],
  );

  /** Forget everything picked from a source that is being taken away. */
  const dropSource = useCallback(
    (deckId: string) => {
      setSections((current) => new Set([...current].filter((key) => !key.startsWith(`${deckId}\u0000`))));
      setVocabIds((current) => {
        const gone = new Set(
          entries.filter((entry) => sourceOf(entry) === deckId).flatMap((entry) => entry.vocab.map((item) => item.id)),
        );
        return new Set([...current].filter((id) => !gone.has(id)));
      });
    },
    [entries],
  );

  /** The selection per source, in the given order, as the API takes it. */
  const picks = useCallback(
    (sourceIds: string[]): SourcePick[] => {
      const owner = new Map(savedOwners.current);
      for (const entry of entries) for (const item of entry.vocab) owner.set(item.id, item.deck_id);
      return sourceIds.map((deckId) => ({
        deck_id: deckId,
        kanji: [...sections]
          .filter((key) => key.startsWith(`${deckId}\u0000`))
          .map((key) => key.slice(deckId.length + 1)),
        vocab_ids: [...vocabIds].filter((id) => owner.get(id) === deckId),
      }));
    },
    [entries, sections, vocabIds],
  );

  const totalWords = useMemo(() => {
    let total = 0;
    for (const [key, entry] of byKey) {
      total += sections.has(key)
        ? entry.vocab.length
        : entry.vocab.filter((item) => vocabIds.has(item.id)).length;
    }
    return total;
  }, [byKey, sections, vocabIds]);

  /** Distinct kanji with something picked; the same kanji from two decks is one. */
  const touchedKanji = useMemo(() => {
    const seen = new Set<string>();
    for (const [key, entry] of byKey) {
      if (isKanaEntry(entry)) continue;
      if (sections.has(key) || entry.vocab.some((item) => vocabIds.has(item.id))) seen.add(entry.kanji);
    }
    return seen.size;
  }, [byKey, sections, vocabIds]);

  return {
    totalWords,
    touchedKanji,
    isEmpty: totalWords === 0,
    isKanjiSelected,
    isVocabSelected,
    selectedCountFor,
    toggleKanji,
    toggleVocab,
    lessonState,
    toggleLesson,
    selectAll,
    clear,
    reset,
    hasPicksFrom,
    dropSource,
    picks,
  };
}
