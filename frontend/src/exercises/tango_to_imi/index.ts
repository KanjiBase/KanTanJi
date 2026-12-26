import { meaningOf } from '../../lib/meaning';
import { choiceQuestions, deckVocab, promptFor, pick } from '../../offline/generators';
import type { VocabItem } from '../../types';
import type { GradedExercise } from '../base';
import { gradeChoice } from '../shared/grading';

/** Word → meaning: the word is shown, its meaning is picked. */
export const tangoToImi = {
  key: 'tango_to_imi' as const,
  skill: 'meaning',
  answerType: 'choice',
  itemTypes: ['word'],
  options: [],
  offline: true,
  homework: true,
  mixable: true,
  selfGraded: false,
  labelKey: 'practice.modeChoice',
  hintKey: 'practice.modeChoiceHint',
  homeworkLabelKey: 'home.pickMeanings',
  minWords: 2,
  furigana: 'prompt',
  pool: deckVocab,
  build({ deck, pool, questionCount, choiceCount }) {
    const words = deckVocab(deck, pool);
    const meaning = (item: VocabItem) => meaningOf(item, pool.language);
    return choiceQuestions({
      deck,
      prompts: pick(words, questionCount, pool.first),
      words,
      choiceCount,
      meaning,
      optionOf: (item) => ({ text: meaning(item) }),
      promptOf: (item) => promptFor(item, false),
    });
  },
  grade: gradeChoice,
  raw: (given) => ({ chosen_meaning: given }),
} satisfies GradedExercise;
