import { useCallback, useMemo, useRef, useState } from 'react';

import {
  EMPTY,
  entriesState,
  entryKey,
  isPicked,
  pickedCount,
  sectionKey,
  selectAll as selectAllOf,
  sourceOf,
  toggleEntries,
  toggleWord,
  type Selection,
} from '../lib/builderSelection';
import { isKanaEntry } from '../offline/kana';
import type { KanjiEntry, SourcePick, VocabItem } from '../types';

export { sectionKey, sourceOf };

/**
 * Tracks what goes into a custom deck, across all of its source decks.
 *
 * The rules are in `lib/builderSelection`; this keeps the state. Every action
 * takes the entries as the page shows them — a whole section, or a view of one
 * holding only one lesson's words — and resolves the whole section itself.
 */
export function useDeckSelection(entries: KanjiEntry[]) {
  const [selection, setSelection] = useState<Selection>(EMPTY);
  //-- Which source each saved word came from, for a source that has not
  //-- loaded (or failed to): its picks must survive a save untouched.
  const savedOwners = useRef(new Map<string, string>());

  const byKey = useMemo(() => {
    const map = new Map<string, KanjiEntry>();
    for (const entry of entries) map.set(entryKey(entry), entry);
    return map;
  }, [entries]);
  const fullOf = useCallback((entry: KanjiEntry) => byKey.get(entryKey(entry)) ?? entry, [byKey]);

  /** Start from what a saved deck takes from each source. */
  const reset = useCallback((picks: SourcePick[] = []) => {
    savedOwners.current = new Map(
      picks.flatMap((pick) => pick.vocab_ids.map((id) => [id, pick.deck_id] as [string, string])),
    );
    setSelection({
      sections: new Set(picks.flatMap((pick) => pick.kanji.map((kanji) => sectionKey(pick.deck_id, kanji)))),
      vocabIds: new Set(picks.flatMap((pick) => pick.vocab_ids)),
    });
  }, []);

  const isVocabSelected = useCallback((item: VocabItem) => isPicked(selection, item), [selection]);
  /** How many of an entry's (or view's) words are in. */
  const selectedCountFor = useCallback((entry: KanjiEntry) => pickedCount(selection, entry), [selection]);
  /** How much of some entries is in: all of their words, some, or none. */
  const stateOf = useCallback((list: KanjiEntry[]) => entriesState(selection, list), [selection]);

  /** Tick or untick entries (a section, a view, a lesson): all in goes out, else all comes in. */
  const toggle = useCallback(
    (list: KanjiEntry[]) => setSelection((current) => toggleEntries(current, list, fullOf)),
    [fullOf],
  );
  const toggleVocab = useCallback(
    (entry: KanjiEntry, item: VocabItem) => setSelection((current) => toggleWord(current, fullOf(entry), item)),
    [fullOf],
  );

  const selectAll = useCallback(() => setSelection(selectAllOf(entries)), [entries]);
  const clear = useCallback(() => setSelection(EMPTY), []);

  /** Whether anything is picked from this source. */
  const hasPicksFrom = useCallback(
    (deckId: string) =>
      [...selection.sections].some((key) => key.startsWith(`${deckId}\u0000`)) ||
      entries.some(
        (entry) => sourceOf(entry) === deckId && entry.vocab.some((item) => selection.vocabIds.has(item.id)),
      ),
    [entries, selection],
  );

  /** Forget everything picked from a source that is being taken away. */
  const dropSource = useCallback(
    (deckId: string) =>
      setSelection((current) => {
        const gone = new Set(
          entries.filter((entry) => sourceOf(entry) === deckId).flatMap((entry) => entry.vocab.map((item) => item.id)),
        );
        return {
          sections: new Set([...current.sections].filter((key) => !key.startsWith(`${deckId}\u0000`))),
          vocabIds: new Set([...current.vocabIds].filter((id) => !gone.has(id))),
        };
      }),
    [entries],
  );

  /** The selection per source, in the given order, as the API takes it. */
  const picks = useCallback(
    (sourceIds: string[]): SourcePick[] => {
      const owner = new Map(savedOwners.current);
      for (const entry of entries) for (const item of entry.vocab) owner.set(item.id, item.deck_id);
      return sourceIds.map((deckId) => ({
        deck_id: deckId,
        kanji: [...selection.sections]
          .filter((key) => key.startsWith(`${deckId}\u0000`))
          .map((key) => key.slice(deckId.length + 1)),
        vocab_ids: [...selection.vocabIds].filter((id) => owner.get(id) === deckId),
      }));
    },
    [entries, selection],
  );

  const totalWords = useMemo(() => {
    let total = 0;
    for (const entry of byKey.values()) total += pickedCount(selection, entry);
    return total;
  }, [byKey, selection]);

  /** Distinct kanji with something picked; the same kanji from two decks is one. */
  const touchedKanji = useMemo(() => {
    const seen = new Set<string>();
    for (const entry of byKey.values()) {
      if (!isKanaEntry(entry) && pickedCount(selection, entry) > 0) seen.add(entry.kanji);
    }
    return seen.size;
  }, [byKey, selection]);

  /** What the deck has: kanji (by character) with something picked, and the picked words without kanji. */
  const inDeck = useMemo(() => {
    const kanji = new Set<string>();
    const words = new Set<string>();
    for (const entry of byKey.values()) {
      if (isKanaEntry(entry)) {
        for (const item of entry.vocab) if (isPicked(selection, item)) words.add(item.id);
      } else if (pickedCount(selection, entry) > 0) {
        kanji.add(entry.kanji);
      }
    }
    return { kanji, words };
  }, [byKey, selection]);

  return {
    totalWords,
    touchedKanji,
    inDeck,
    isEmpty: totalWords === 0,
    isVocabSelected,
    selectedCountFor,
    stateOf,
    toggle,
    toggleVocab,
    selectAll,
    clear,
    reset,
    hasPicksFrom,
    dropSource,
    picks,
  };
}
