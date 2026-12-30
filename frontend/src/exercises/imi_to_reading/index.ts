import { meaningOf } from '../../lib/meaning';
import { deckVocab, meaningPrompt, pick, typedQuestions, type PoolOptions } from '../../offline/generators';
import { containsKanji, isTypableWord, optionalForms } from '../../offline/kana';
import { meaningsTooClose } from '../../offline/similarity';
import type { DeckDetail, VocabItem } from '../../types';
import type { GradedExercise } from '../base';
import { gradeTyped } from '../shared/grading';

/** Asks for the kanji of a word that has them; its reading no longer counts. */
export const REQUIRE_KANJI = 'require_kanji';

/** The words meaning → word, written, asks for: those a learner can type. */
function writtenWordPool(deck: DeckDetail, pool: PoolOptions): VocabItem[] {
  return deckVocab(deck, pool).filter((item) => isTypableWord(item.reading));
}

/** How a word is written: its kanji spelling, or its kana for a word without. */
function writtenForms(item: VocabItem): string[] {
  return optionalForms(containsKanji(item.surface) ? item.surface : item.reading);
}

/**
 * The answer shown as the model: the reading, or with `requireKanji` the word
 * as it is written. `(お)みず` gives the full form. Mirrors `written_model`.
 */
function writtenModel(prompt: VocabItem, requireKanji = false): string {
  return (requireKanji ? writtenForms(prompt) : optionalForms(prompt.reading))[0];
}

/**
 * Every answer that is right besides the model (`writtenModel`): the reading
 * without an optional part (`みず` for `(お)みず`), its kanji spelling, then
 * each word of the pool meaning (nearly) the same, by reading and by spelling
 * — each both ways when it has an optional part. With `requireKanji`, only
 * kanji spellings: the word's, and each synonym's that has kanji (a synonym
 * written in kana, がくせい beside 学生, would let the reading in); a word itself
 * written without kanji is asked in kana either way. Mirrors `accepted_forms`
 * on the server, in the same order.
 */
function acceptedForms(
  prompt: VocabItem,
  pool: VocabItem[],
  meaning: (item: VocabItem) => string,
  requireKanji = false,
): string[] {
  const kanji = requireKanji && containsKanji(prompt.surface);
  const formsOf = (item: VocabItem): string[] =>
    kanji
      ? containsKanji(item.surface)
        ? optionalForms(item.surface)
        : []
      : [...optionalForms(item.reading), ...(containsKanji(item.surface) ? optionalForms(item.surface) : [])];
  const model = writtenModel(prompt, kanji);
  const forms: string[] = formsOf(prompt);
  const asked = meaning(prompt);
  for (const item of pool) {
    if (item.id === prompt.id || !meaningsTooClose(meaning(item), asked)) continue;
    forms.push(...formsOf(item));
  }
  return [...new Set(forms)].filter((form) => form !== model);
}

/**
 * Meaning → word, written: the meaning is shown, the word is typed in kana —
 * or, with `REQUIRE_KANJI`, a word that has kanji is typed with them. The way
 * to practise writing a word with no kanji, which word → reading cannot ask
 * (the answer would be on screen).
 */
export const imiToReading = {
  key: 'imi_to_reading' as const,
  skill: 'recall',
  answerType: 'text',
  itemTypes: ['word'],
  options: [
    {
      key: REQUIRE_KANJI,
      offKey: 'practice.kanaAccepted',
      offHintKey: 'practice.kanaAcceptedHint',
      onKey: 'practice.kanjiRequired',
      onHintKey: 'practice.kanjiRequiredHint',
    },
  ],
  offline: true,
  homework: true,
  mixable: true,
  selfGraded: false,
  labelKey: 'practice.modeWriteWord',
  hintKey: 'practice.modeWriteWordHint',
  homeworkLabelKey: 'home.writeWords',
  minWords: 1,
  furigana: null,
  pool: writtenWordPool,
  build({ deck, pool, questionCount, options }) {
    const words = writtenWordPool(deck, pool);
    const meaning = (item: VocabItem) => meaningOf(item, pool.language);
    const requireKanji = options[REQUIRE_KANJI] === true;
    return typedQuestions(pick(words, questionCount, pool.first), (item) => ({
      prompt: meaningPrompt(item, meaning(item)),
      answer: {
        // (お)みず: the full form; みず is among the accepted ones.
        expectedText: writtenModel(item, requireKanji),
        acceptedForms: acceptedForms(item, words, meaning, requireKanji),
        kanjiOnly: requireKanji && containsKanji(item.surface),
        word: { surface: item.surface, reading: item.reading, segments: item.segments },
      },
    }));
  },
  grade: gradeTyped,
  raw: (given) => ({ text: given }),
} satisfies GradedExercise;
