import React from 'react';

import Banner from '../../components/Banner';
import { useI18n } from '../../i18n';
import ChoiceQuestion from '../shared/ChoiceQuestion';
import type { FeedbackProps, QuestionProps } from '../shared/types';

export function Question(props: QuestionProps) {
  const { t } = useI18n();
  return <ChoiceQuestion {...props} task={t('quiz.whatMeaning')} rubyOn="prompt" />;
}

export function Feedback({ question, result }: FeedbackProps) {
  const { t } = useI18n();
  const { surface: word, reading } = question.prompt;
  const right = question.options.find((option) => option.id === result.correct_option_id);
  return (
    <Banner tone={result.is_correct ? 'success' : 'error'}>
      {result.is_correct
        ? t('quiz.correctFeedback', { word, reading })
        : t('quiz.wrongFeedback', { word, reading, meaning: right?.text ?? '' })}
    </Banner>
  );
}
