import { toHiragana } from '../offline/kana';
import type { DeckDetail } from '../types';
import type { UnitRef } from './preferences';

/**
 * Own decks KanjiBase has too, and what becomes of the words only the own one
 * has. The server compares again before anything changes
 * (`backend/app/services/kanjibase_copies.py`).
 */

/** From this share of its words on, a deck is a copy (`FITS` on the server). */
const FITS = 0.9;

export type CopyUnit = UnitRef & { words: number; of: number; suggested: boolean };
export type CopyText = { title: string; reading: string; meanings: Record<string, string> };
export type CopyExtra = { id: string; surface: string; reading: string; meanings: Record<string, string>; linked: boolean };
export type CopyFound = {
  order: string | null;
  total: number;
  matched: number;
  fits: boolean;
  units: CopyUnit[];
  extras: CopyExtra[];
  differences: { kind: 'word' | 'kanji'; mine: CopyText; theirs: CopyText }[];
};
export type CopyDecision = {
  move: { word_ids: string[]; to_deck: string | null; new_title: string }[];
  link: { word_id: string; kb_entity_id: string }[];
  drop: string[];
};

const spelling = (word: { surface: string; reading: string }) => `${word.surface}|${toHiragana(word.reading)}`;

/** The names an order's words go by, to find others among. */
export function orderNames(decks: DeckDetail[]): Set<string>[] {
  return decks
    .filter((deck) => deck.kind === 'library')
    .map((deck) => new Set(deck.entries.flatMap((entry) => entry.vocab.flatMap((word) => [word.kb_entity_id ?? '', spelling(word)]))));
}

/** Whether one order has nearly all words of an own deck. */
export function isCopy(deck: DeckDetail, orders: Set<string>[]): boolean {
  const words = deck.entries.flatMap((entry) => entry.vocab);
  if (words.length === 0) return false;
  return orders.some((names) => words.filter((word) => names.has(word.kb_entity_id || spelling(word))).length >= FITS * words.length);
}

/** Where an extra word goes; `link` with the KanjiBase word it is. */
export type Place = { to: 'new' | 'deck' | 'drop' } | { to: 'link'; id: string; name: string };

/** What to tell the server, or null while a word has no place yet. */
export function decisionOf(
  extras: CopyExtra[],
  places: Readonly<Record<string, Place>>,
  { newTitle, deckId }: { newTitle: string; deckId: string | null },
): CopyDecision | null {
  const at = (to: Place['to']) => extras.filter((word) => places[word.id]?.to === to).map((word) => word.id);
  const [fresh, moved, dropped] = [at('new'), at('deck'), at('drop')];
  if (extras.some((word) => !places[word.id]) || (fresh.length && !newTitle.trim()) || (moved.length && !deckId)) return null;
  return {
    move: [
      ...(fresh.length ? [{ word_ids: fresh, to_deck: null, new_title: newTitle.trim() }] : []),
      ...(moved.length ? [{ word_ids: moved, to_deck: deckId, new_title: '' }] : []),
    ],
    link: extras.flatMap((word) => {
      const place = places[word.id];
      return place.to === 'link' ? [{ word_id: word.id, kb_entity_id: place.id }] : [];
    }),
    drop: dropped,
  };
}
