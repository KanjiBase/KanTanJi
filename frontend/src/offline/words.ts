import type { TargetDeck } from '../lib/words';
import { enqueue, newId, pending, type OutboxOp } from './outbox';

export const WORD_OP = 'word.add';

export type NewWord = {
  deck: TargetDeck;
  tango: string;
  meaning: string;
  language: string;
  kanjibase: { id: string; choice: 'replace' | 'keep' } | null;
};

/** Queue a word for a deck. It is in the deck once it has been handed in. */
export function addWord({ deck, tango, meaning, language, kanjibase }: NewWord): Promise<OutboxOp> {
  return enqueue(WORD_OP, {
    word_id: newId(),
    deck_id: deck.id,
    ...(deck.isNew ? { new_deck_title: deck.title } : {}),
    tango,
    meaning,
    language,
    ...(kanjibase ? { kb_entity_id: kanjibase.id, kb_choice: kanjibase.choice } : {}),
  });
}

/** The words still waiting on this device. */
export async function queuedWords(): Promise<OutboxOp[]> {
  return (await pending()).filter((op) => op.kind === WORD_OP);
}
