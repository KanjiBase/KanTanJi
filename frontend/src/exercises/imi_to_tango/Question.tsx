import React from 'react';

import Banner from '../../components/Banner';
import { useI18n } from '../../i18n';
import ChoiceQuestion from '../shared/ChoiceQuestion';
import type { FeedbackProps, QuestionProps } from '../shared/types';

export function Question(props: QuestionProps) {
  const { t } = useI18n();
  return <ChoiceQuestion {...props} task={t('quiz.whichWord')} rubyOn="options" />;
}

export function Feedback({ question, result }: FeedbackProps) {
  const { t } = useI18n();
  const right = question.options.find((option) => option.id === result.correct_option_id);
  const word = right?.text ?? '';
  const reading = (right?.segments ?? []).map((segment) => segment.ruby ?? segment.text).join('');
  return (
    <Banner tone={result.is_correct ? 'success' : 'error'}>
      {result.is_correct
        ? t('quiz.correctFeedback', { word, reading })
        : t('quiz.wrongWordFeedback', { word, reading, meaning: question.prompt.meaning ?? '' })}
    </Banner>
  );
}
