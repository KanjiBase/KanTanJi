import type { ReactNode } from 'react';

import type { AnswerInput } from '../../api/quiz';
import type { AnswerResult, QuizQuestion } from '../../types';
import type { ExerciseOptions } from '../base';

export type QuestionProps = {
  question: QuizQuestion;
  /** How it was graded; `null` until it is answered. */
  result: AnswerResult | null;
  /** The exercise's switches that are on. */
  options: ExerciseOptions;
  submitting: boolean;
  /** Whether furigana shows, where the exercise has any to show. */
  rubyShown: boolean;
  /** The link that shows and hides it. */
  rubyToggle: ReactNode;
  /** An answer in practice; in a test only a draft, until the paper is handed in. */
  onAnswer: (input: AnswerInput) => void;
  /** Set for a teacher's test: nothing is right or wrong until the paper is in. */
  test?: { draft: AnswerInput | undefined };
};

export type FeedbackProps = {
  question: QuizQuestion;
  result: AnswerResult;
};
