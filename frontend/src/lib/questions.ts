import type { QuestionDraft } from '../api/teaching';
import type { TranslationKey } from '../i18n';
import type { ResultsShown, TestQuestion } from '../types';

export function blankQuestion(answerType: 'choice' | 'text'): QuestionDraft {
  const text = answerType === 'text';
  return {
    answer_type: answerType,
    prompt: '',
    prompt_note: '',
    expected_text: text ? '' : null,
    accept_kana: false,
    kana_answer: null,
    accepted_answers: [],
    points: 1,
    options: text
      ? []
      : [
          { text: '', is_correct: true, note: '' },
          { text: '', is_correct: false, note: '' },
        ],
  };
}

export const questionDraft = (question: TestQuestion): QuestionDraft => ({
  answer_type: question.answer_type,
  prompt: question.prompt,
  prompt_note: question.prompt_note,
  expected_text: question.expected_text,
  // A saved kana form is the tick: the server keeps one only when asked.
  accept_kana: question.kana_answer !== null,
  kana_answer: question.kana_answer,
  accepted_answers: question.accepted_answers.map((row) => ({ ...row })),
  points: question.points,
  options: question.options.map((option) => ({
    text: option.text,
    is_correct: Boolean(option.is_correct),
    note: option.note ?? '',
  })),
});

/** Whether something in it is still to be filled in. */
export function isUnfinished({ prompt, answer_type, expected_text, options }: QuestionDraft): boolean {
  if (!prompt.trim()) return true;
  if (answer_type === 'text') return !expected_text?.trim();
  return options.length < 2 || options.some((one) => !one.text.trim()) || !options.some((one) => one.is_correct);
}

/** The right answer, for a line about the question. */
export const answerOf = ({ answer_type, expected_text, options }: QuestionDraft): string =>
  (answer_type === 'text' ? expected_text : options.find((one) => one.is_correct)?.text) ?? '';

/** Why the chosen time to show answers would never come, if it would not. `closes`: whether there is a deadline. */
export function releaseProblem(rule: ResultsShown, limit: number | null | undefined, closes: boolean): TranslationKey | null {
  if (rule === 'on_close' && !closes) return 'tests.resultsNeedDeadline';
  return rule === 'after_last_attempt' && !limit ? 'tests.resultsNeedLimit' : null;
}
