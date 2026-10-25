import { useCallback, useMemo, useState } from 'react';

import type { KanjiEntry, VocabItem } from '../types';

/**
 * Tracks what goes into a custom deck.
 *
 * Two kinds of selection are kept apart so the saved deck stays meaningful:
 * a whole kanji (everything it teaches) and individual words. Selecting every
 * word of a kanji by hand collapses into "whole kanji", and unticking one word
 * of a whole kanji expands back into individual words — so the checkboxes
 * always behave the way they look.
 */
export function useDeckSelection(entries: KanjiEntry[]) {
  const [kanji, setKanji] = useState<Set<string>>(new Set());
  const [vocabIds, setVocabIds] = useState<Set<string>>(new Set());

  const byKanji = useMemo(() => {
    const map = new Map<string, VocabItem[]>();
    for (const entry of entries) map.set(entry.kanji, entry.vocab);
    return map;
  }, [entries]);

  const reset = useCallback((nextKanji: string[] = [], nextVocab: string[] = []) => {
    setKanji(new Set(nextKanji));
    setVocabIds(new Set(nextVocab));
  }, []);

  const isKanjiSelected = useCallback((value: string) => kanji.has(value), [kanji]);

  const isVocabSelected = useCallback(
    (item: VocabItem) => kanji.has(item.kanji) || vocabIds.has(item.id),
    [kanji, vocabIds],
  );

  const selectedCountFor = useCallback(
    (entry: KanjiEntry) =>
      kanji.has(entry.kanji)
        ? entry.vocab.length
        : entry.vocab.filter((item) => vocabIds.has(item.id)).length,
    [kanji, vocabIds],
  );

  const toggleKanji = useCallback(
    (entry: KanjiEntry) => {
      const ids = entry.vocab.map((item) => item.id);
      const wasWhole = kanji.has(entry.kanji);
      const hasSome = !wasWhole && ids.some((id) => vocabIds.has(id));

      setVocabIds((current) => {
        const next = new Set(current);
        // Either way the individual picks for this kanji become redundant.
        for (const id of ids) next.delete(id);
        return next;
      });
      setKanji((current) => {
        const next = new Set(current);
        // A partial selection fills up; a full one clears.
        if (wasWhole) next.delete(entry.kanji);
        else if (hasSome || ids.length > 0) next.add(entry.kanji);
        return next;
      });
    },
    [kanji, vocabIds],
  );

  const toggleVocab = useCallback(
    (entry: KanjiEntry, item: VocabItem) => {
      if (kanji.has(entry.kanji)) {
        // Drop out of "whole kanji" mode, keeping every other word ticked.
        setKanji((current) => {
          const next = new Set(current);
          next.delete(entry.kanji);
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

      // All of them ticked by hand? Store it as the whole kanji instead.
      if (entry.vocab.every((other) => nextVocab.has(other.id))) {
        for (const other of entry.vocab) nextVocab.delete(other.id);
        setKanji((current) => new Set(current).add(entry.kanji));
      }
      setVocabIds(nextVocab);
    },
    [kanji, vocabIds],
  );

  /**
   * How much of a lesson is in the deck: every kanji whole (`checked`),
   * nothing at all (`unchecked`), or anything in between (`partial`).
   */
  const lessonState = useCallback(
    (lessonEntries: KanjiEntry[]): 'checked' | 'partial' | 'unchecked' => {
      if (lessonEntries.length === 0) return 'unchecked';
      if (lessonEntries.every((entry) => kanji.has(entry.kanji))) return 'checked';
      const touched = lessonEntries.some(
        (entry) => kanji.has(entry.kanji) || entry.vocab.some((item) => vocabIds.has(item.id)),
      );
      return touched ? 'partial' : 'unchecked';
    },
    [kanji, vocabIds],
  );

  /**
   * Tick or untick a whole lesson. A lesson that is entirely in goes out;
   * anything less comes all the way in, as whole kanji — the same
   * "collapse into whole kanji" rule ticking word by word follows.
   */
  const toggleLesson = useCallback(
    (lessonEntries: KanjiEntry[]) => {
      const removing = lessonEntries.length > 0 && lessonEntries.every((entry) => kanji.has(entry.kanji));
      setKanji((current) => {
        const next = new Set(current);
        for (const entry of lessonEntries) {
          if (removing) next.delete(entry.kanji);
          else next.add(entry.kanji);
        }
        return next;
      });
      setVocabIds((current) => {
        const next = new Set(current);
        for (const entry of lessonEntries) for (const item of entry.vocab) next.delete(item.id);
        return next;
      });
    },
    [kanji],
  );

  const selectAll = useCallback(() => {
    setKanji(new Set(entries.map((entry) => entry.kanji)));
    setVocabIds(new Set());
  }, [entries]);

  const clear = useCallback(() => {
    setKanji(new Set());
    setVocabIds(new Set());
  }, []);

  const totalWords = useMemo(() => {
    let total = 0;
    for (const [value, items] of byKanji) {
      total += kanji.has(value) ? items.length : items.filter((i) => vocabIds.has(i.id)).length;
    }
    return total;
  }, [byKanji, kanji, vocabIds]);

  const touchedKanji = useMemo(() => {
    const seen = new Set(kanji);
    for (const entry of entries) {
      if (entry.vocab.some((item) => vocabIds.has(item.id))) seen.add(entry.kanji);
    }
    return seen.size;
  }, [entries, kanji, vocabIds]);

  return {
    kanji: [...kanji],
    vocabIds: [...vocabIds],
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
  };
}
