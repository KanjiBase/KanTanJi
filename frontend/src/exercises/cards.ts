import { deckVocab, type PoolOptions } from '../offline/generators';
import type { DeckDetail, KanjiEntry } from '../types';
import type { CardExercise } from './base';
import type { Item } from './items';

/**
 * Flash cards. They have no questions to make or grade: `lib/today.ts` deals
 * them and `ReviewScreen` shows them. Twin of `backend/app/exercises/cards.py`.
 */

/** A kanji's meaning, in that language or not at all; without one, in the first it has. */
export function kanjiMeaning(entry: Pick<KanjiEntry, 'meanings'>, language?: string | null): string {
  const meanings = entry.meanings ?? {};
  return (language ? meanings[language] : Object.values(meanings)[0]) ?? '';
}

function kanjiPool(deck: DeckDetail, pool: PoolOptions): Item[] {
  // A choice of words, by hand or by tag, is of no kanji.
  if (pool.wordIds?.length || pool.labels?.length) return [];
  return deck.entries
    .filter(
      (entry) =>
        entry.kanji &&
        (!pool.lessonKeys?.length || (entry.lesson != null && pool.lessonKeys.includes(entry.lesson))) &&
        (!pool.characters?.length || pool.characters.includes(entry.kanji)) &&
        kanjiMeaning(entry, pool.language),
    )
    .map((entry) => ({ type: 'kanji', id: entry.kanji, entry }));
}

const cardPool = (deck: DeckDetail, pool: PoolOptions): Item[] => [
  ...kanjiPool(deck, pool),
  ...deckVocab(deck, pool).map((word) => ({ type: 'word' as const, id: word.id, word })),
];

const card = {
  answerType: 'card',
  itemTypes: ['word', 'kanji'],
  options: [],
  offline: true,
  homework: false,
  mixable: true,
  selfGraded: true,
  minWords: 1,
  drawn: false,
  pool: cardPool,
} as const;

export const cardMeaning = {
  ...card,
  key: 'card_meaning' as const,
  skill: 'meaning',
  front: 'item',
  labelKey: 'practice.modeCardMeaning',
  hintKey: 'practice.modeCardMeaningHint',
  homeworkLabelKey: 'practice.modeCardMeaning',
} satisfies CardExercise;

export const cardRecall = {
  ...card,
  key: 'card_recall' as const,
  skill: 'recall',
  front: 'meaning',
  labelKey: 'practice.modeCardRecall',
  hintKey: 'practice.modeCardRecallHint',
  homeworkLabelKey: 'practice.modeCardRecall',
} satisfies CardExercise;

/** Written stroke by stroke. The pad helps along; how it went, the learner says. */
export const drawKanji = {
  ...card,
  key: 'draw_kanji' as const,
  skill: 'writing',
  itemTypes: ['kanji'],
  front: 'meaning',
  drawn: true,
  pool: kanjiPool,
  labelKey: 'practice.modeDrawKanji',
  hintKey: 'practice.modeDrawKanjiHint',
  homeworkLabelKey: 'practice.modeDrawKanji',
} satisfies CardExercise;
