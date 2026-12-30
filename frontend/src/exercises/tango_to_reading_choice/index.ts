import { meaningOf } from '../../lib/meaning';
import { choiceQuestions, pick, promptFor } from '../../offline/generators';
import { optionalForms } from '../../offline/kana';
import { wordReadings } from '../../offline/readings';
import { pickReadingDistractors } from '../../offline/similarity';
import type { VocabItem } from '../../types';
import type { GradedExercise } from '../base';
import { gradeChoice } from '../shared/grading';
import { readingPool } from '../tango_to_reading';

/** Word → reading, picked: the word is shown, its reading chosen among look-alikes. */
export const tangoToReadingChoice = {
  key: 'tango_to_reading_choice' as const,
  skill: 'reading',
  answerType: 'choice',
  itemTypes: ['word'],
  options: [],
  offline: true,
  homework: true,
  mixable: true,
  selfGraded: false,
  labelKey: 'practice.modeReadingChoice',
  hintKey: 'practice.modeReadingChoiceHint',
  homeworkLabelKey: 'home.pickReadings',
  minWords: 2,
  furigana: null,
  pool: readingPool,
  build({ deck, pool, questionCount, choiceCount }) {
    const words = readingPool(deck, pool);
    const everyWord = deck.entries.flatMap((entry) => entry.vocab);
    const meaning = (item: VocabItem) => meaningOf(item, pool.language);
    return choiceQuestions({
      deck,
      prompts: pick(words, questionCount, pool.first),
      words,
      choiceCount,
      meaning,
      optionOf: (item) => ({ text: optionalForms(wordReadings(item, everyWord, meaning)[0].reading)[0] }),
      promptOf: (item) => promptFor(item, true),
      // Every reading of every entry written the same is right (十分), so
      // none of them may be a wrong option.
      others: (prompt, count, lessonOf) =>
        pickReadingDistractors(
          prompt,
          words,
          count,
          wordReadings(prompt, everyWord, meaning).map((reading) => reading.reading),
          Math.random,
          lessonOf,
        ).map((text) => ({ text })),
    });
  },
  grade: gradeChoice,
  raw: (given) => ({ text: given }),
} satisfies GradedExercise;
