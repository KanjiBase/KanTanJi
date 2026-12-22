import type { VocabItem } from '../types';

/**
 * What an answer is about, named the same in every deck: a KanjiBase word by
 * its entity id, any other by its row. Twin of `backend/app/exercises/items.py`.
 */
export function itemRef(word: VocabItem): string {
  return `word:${word.kb_entity_id || word.id}`;
}
