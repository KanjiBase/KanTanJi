import type { VocabItem } from '../types';
import { isTypableReading, normaliseReading, optionalForms } from './kana';

/**
 * A word written the same as another entry of the deck.
 *
 * 十分 is two words: じゅっぷん, "ten minutes", and じゅうぶん, "enough". The
 * word → reading exercise shows only 十分, so either reading is right, and
 * both are shown once it is answered: the one the answer was compared with
 * first, the other as a second meaning.
 *
 * Port of `word_readings`, `word_reading_answers` and `readings_shown` in
 * `backend/app/services/answer_matching.py`; the `homographs` cases of
 * `data/grading-fixtures.json` check that the two agree.
 */

/** One way a written word is read, and what it means read that way. */
export type WordReading = {
  /** As the deck has it, optional part and all: `(お)みず`. */
  reading: string;
  meaning: string;
};

function formsOf(reading: string): string[] {
  return optionalForms(reading).map(normaliseReading);
}

/**
 * Every way the deck reads the word asked about: its own reading first, then
 * that of each other entry written the same, in deck order. The whole deck
 * counts, not only the lessons being practised. Only readings a learner can
 * type count, and each once: the same word listed under each of its kanji is
 * one reading.
 */
export function wordReadings(
  prompt: VocabItem,
  vocab: VocabItem[],
  meaning: (item: VocabItem) => string,
): WordReading[] {
  const readings: WordReading[] = [{ reading: prompt.reading, meaning: meaning(prompt) }];
  const seen = new Set(formsOf(prompt.reading));
  for (const item of vocab) {
    if (item.surface !== prompt.surface || !isTypableReading(item.reading)) continue;
    const forms = formsOf(item.reading);
    if (forms.every((form) => seen.has(form))) continue;
    for (const form of forms) seen.add(form);
    readings.push({ reading: item.reading, meaning: meaning(item) });
  }
  return readings;
}

/**
 * The model answer and what else is right, over every reading of a word: the
 * first reading's full form, then its form without the optional part, then
 * each further reading's forms. In that order, so when two are equally near a
 * wrong answer the earlier one is shown.
 */
export function wordReadingAnswers(readings: WordReading[]): { model: string; accepted: string[] } {
  const [model, ...shorter] = optionalForms(readings[0].reading);
  const forms = [...shorter, ...readings.slice(1).flatMap((item) => optionalForms(item.reading))];
  return { model, accepted: [...new Set(forms)].filter((form) => form !== model) };
}

/**
 * The readings in the order shown once answered: the one the answer was
 * compared with first, so its meaning goes with the diff, then the others.
 */
export function readingsShown(readings: WordReading[], comparedWith: string | null): WordReading[] {
  const target = normaliseReading(comparedWith ?? '');
  const index = readings.findIndex((item) => formsOf(item.reading).includes(target));
  if (index < 0) return [...readings];
  return [readings[index], ...readings.slice(0, index), ...readings.slice(index + 1)];
}
