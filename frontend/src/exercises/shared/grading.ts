import type { AnswerInput } from '../../api/quiz';
import type { AnswerKey } from '../../offline/generators';
import { containsKanji, gradeAgainstForms, normaliseReading } from '../../offline/kana';
import { readingsShown } from '../../offline/readings';
import type { Graded } from '../base';

export function gradeChoice(input: AnswerInput, key: AnswerKey): Graded {
  const right = 'optionId' in input && input.optionId === key.correctOptionId;
  return { credit: right ? 1 : 0, expectedText: null, diff: [], readings: null };
}

export function gradeTyped(input: AnswerInput, key: AnswerKey): Graded {
  const raw = 'text' in input ? input.text : '';
  const typed = normaliseReading(raw);
  // The reading first, then any other accepted form (a word's kanji, a
  // synonym) — the order the server tries them in.
  const graded = gradeAgainstForms(raw, [key.expectedText ?? '', ...(key.acceptedForms ?? [])]);
  // A word written the same as another (十分): every reading, the one
  // compared with first, so the screen pairs it with its meaning.
  const readings = key.readings ? readingsShown(key.readings, graded.comparedWith) : null;
  // Nothing typed is no answer, whatever the distance: for a one-kana word
  // the empty string is "one edit away" and would otherwise earn half a
  // point. The server scores it 0, and the preview must agree.
  const credit = typed ? graded.credit : 0;
  // With kanji asked for, an answer with none is not "one character off"
  // (め for 目): unless it is an accepted form outright, it earns nothing,
  // and the answer shown is the word as written rather than a synonym.
  if (key.kanjiOnly && credit < 1 && !containsKanji(typed)) {
    const model = gradeAgainstForms(raw, [key.expectedText ?? '']);
    return { credit: 0, expectedText: model.comparedWith, diff: model.cells, readings };
  }
  return { credit, expectedText: graded.comparedWith, diff: graded.cells, readings };
}
