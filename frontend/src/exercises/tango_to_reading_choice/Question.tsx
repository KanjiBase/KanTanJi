import React from 'react';

import Banner from '../../components/Banner';
import { useI18n } from '../../i18n';
import ChoiceQuestion from '../shared/ChoiceQuestion';
import type { FeedbackProps, QuestionProps } from '../shared/types';

export function Question(props: QuestionProps) {
  const { t } = useI18n();
  return <ChoiceQuestion {...props} task={t('quiz.whatReading')} rubyOn={null} />;
}

export function Feedback({ question, result }: FeedbackProps) {
  const { t } = useI18n();
  const word = question.prompt.surface;
  const right = question.options.find((option) => option.id === result.correct_option_id)?.text ?? '';
  return (
    <Banner tone={result.is_correct ? 'success' : 'error'}>
      {result.is_correct
        ? t('quiz.correctFeedback', { word, reading: right })
        : t('quiz.wrongReadingFeedback', { word, reading: right })}
    </Banner>
  );
}
