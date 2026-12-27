import { kanjiMeaning } from '../exercises/cards';
import { itemRef } from '../exercises/items';
import type { DeckDetail } from '../types';
import { meaningOf } from './meaning';

/** What an item is called: the word or kanji, how it is read, what it means. */
export type ItemName = { text: string; reading: string; meaning: string };

/**
 * How an item's name is shown: a word as the learner chose to see Japanese
 * (`ScriptContext`), a kanji as itself, which it is about.
 */
export const nameShown = (ref: string, { text, reading }: ItemName, writeWord: (surface: string, reading: string) => string): string =>
  ref.startsWith('kanji:') ? text : writeWord(text, reading);

/** Every item of these decks by its reference, the first deck's name for each. */
export function itemNames(decks: DeckDetail[], language: string | null): Map<string, ItemName> {
  const names = new Map<string, ItemName>();
  const add = (ref: string, name: ItemName) => {
    if (!names.has(ref)) names.set(ref, name);
  };
  for (const entry of decks.flatMap((deck) => deck.entries)) {
    if (entry.kanji) {
      add(`kanji:${entry.kanji}`, {
        text: entry.kanji,
        reading: [...entry.onyomi, ...entry.kunyomi].join('、'),
        meaning: kanjiMeaning(entry, language),
      });
    }
    for (const word of entry.vocab) {
      const name = { text: word.surface, reading: word.reading, meaning: meaningOf(word, language) };
      add(itemRef(word), name);
      add(`word:${word.id}`, name);
    }
  }
  return names;
}
