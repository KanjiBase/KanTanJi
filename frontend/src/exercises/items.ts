import type { KanjiEntry, VocabItem } from '../types';

/** What an exercise can ask about. Nothing but `id` is common to both. */
export type KanjiItem = { type: 'kanji'; id: string; entry: KanjiEntry };
export type WordItem = { type: 'word'; id: string; word: VocabItem };
export type Item = WordItem | KanjiItem;

/**
 * What an answer is about, named the same in every deck: a KanjiBase word by
 * its entity id, any other by its row, a kanji by itself. Twin of `backend/app/exercises/items.py`.
 */
export function itemRef(word: VocabItem): string {
  return `word:${word.kb_entity_id || word.id}`;
}

export function refOf(item: Item): string {
  return item.type === 'kanji' ? `kanji:${item.id}` : itemRef(item.word);
}
