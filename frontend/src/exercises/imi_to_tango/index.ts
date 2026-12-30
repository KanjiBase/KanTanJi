import { meaningOf } from '../../lib/meaning';
import { choiceQuestions, deckVocab, meaningPrompt, pick } from '../../offline/generators';
import type { VocabItem } from '../../types';
import type { GradedExercise } from '../base';
import { gradeChoice } from '../shared/grading';

/**
 * Meaning → word: the meaning is shown, the word is picked from look-alikes.
 * Every usable word is asked; one written in kana gets kana look-alikes
 * (`similarity.ts`), so the script gives nothing away. The options carry their
 * furigana for after the answer; the prompt carries nothing of the word.
 */
export const imiToTango = {
  key: 'imi_to_tango' as const,
  skill: 'recall',
  answerType: 'choice',
  itemTypes: ['word'],
  options: [],
  offline: true,
  homework: true,
  mixable: true,
  selfGraded: false,
  labelKey: 'practice.modeWord',
  hintKey: 'practice.modeWordHint',
  homeworkLabelKey: 'home.pickWords',
  minWords: 2,
  furigana: 'options',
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
      optionOf: (item) => ({ text: item.surface, segments: item.segments }),
      promptOf: (item) => meaningPrompt(item, meaning(item)),
    });
  },
  grade: gradeChoice,
  raw: (given) => ({ chosen_word: given }),
} satisfies GradedExercise;
