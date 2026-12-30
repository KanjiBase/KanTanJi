import { meaningOf } from '../../lib/meaning';
import { deckVocab, promptFor, pick, typedQuestions, type PoolOptions } from '../../offline/generators';
import { containsKanji, isTypableReading } from '../../offline/kana';
import { wordReadingAnswers, wordReadings } from '../../offline/readings';
import type { DeckDetail, VocabItem } from '../../types';
import type { GradedExercise } from '../base';
import { gradeTyped } from '../shared/grading';

/**
 * The words word → reading asks for: only those that have kanji to decode and
 * whose reading is pure kana — some entries mix in katakana loanwords or
 * punctuation, which would be unfair. A reading with an optional part, (お)みず,
 * is right with it and without.
 */
export function readingPool(deck: DeckDetail, pool: PoolOptions): VocabItem[] {
  return deckVocab(deck, pool).filter(
    (item) => containsKanji(item.surface) && isTypableReading(item.reading),
  );
}

/** Word → reading: the word is shown, its reading is typed. */
export const tangoToReading = {
  key: 'tango_to_reading' as const,
  skill: 'reading',
  answerType: 'text',
  itemTypes: ['word'],
  options: [],
  offline: true,
  homework: true,
  mixable: true,
  selfGraded: false,
  labelKey: 'practice.modeWriting',
  hintKey: 'practice.modeWritingHint',
  homeworkLabelKey: 'home.typeReadings',
  minWords: 1,
  furigana: null,
  pool: readingPool,
  build({ deck, pool, questionCount }) {
    // Every entry of the deck, not only the pool: a word written the same as
    // another (十分: じゅっぷん, じゅうぶん) is right read either way, whichever
    // lesson teaches the other reading.
    const everyWord = deck.entries.flatMap((entry) => entry.vocab);
    const meaning = (item: VocabItem) => meaningOf(item, pool.language);
    return typedQuestions(pick(readingPool(deck, pool), questionCount, pool.first), (item) => {
      const readings = wordReadings(item, everyWord, meaning);
      const { model, accepted } = wordReadingAnswers(readings);
      return {
        prompt: promptFor(item, true),
        answer: {
          expectedText: model,
          acceptedForms: accepted,
          readings: readings.length > 1 ? readings : undefined,
        },
      };
    });
  },
  grade: gradeTyped,
  raw: (given) => ({ text: given }),
} satisfies GradedExercise;
