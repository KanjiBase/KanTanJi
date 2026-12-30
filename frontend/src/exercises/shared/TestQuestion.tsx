import React from 'react';

import { useI18n } from '../../i18n';
import ChoiceQuestion from './ChoiceQuestion';
import TypedQuestion from './TypedQuestion';
import type { QuestionProps } from './types';

/** A teacher's own question: no exercise made it, so its answer type says how it looks. */
export default function TestQuestion(props: QuestionProps) {
  const { t } = useI18n();
  // It need not ask for a reading.
  return props.question.answer_type === 'text' ? (
    <TypedQuestion {...props} task={t('quiz.typeAnswer')} />
  ) : (
    <ChoiceQuestion {...props} task={t('quiz.chooseAnswer')} rubyOn="prompt" />
  );
}
