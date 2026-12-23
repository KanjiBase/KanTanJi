import { isUnfinished } from '../lib/questions';
import { chosen, type StepKind } from './base';

export const questions: StepKind = {
  key: 'questions',
  labelKey: 'steps.questions',
  hintKey: 'steps.questionsHint',
  places: ['unit', 'homework', 'test'],
  start: (place) => (place === 'unit' ? { kind: 'homework' } : {}),
  finishable: () => true,
  usesDeck: false,
  hasPassMark: true,
  name: (step, { t }) => step.title || t('steps.questions'),
  detail: (step, { t }) => (step.question_count != null ? t('steps.questionsCount', { count: step.question_count }) : null),
  problem: ({ questions: asked = [], settings }) => {
    if (asked.length === 0) return 'steps.needQuestions';
    if (asked.some(isUnfinished)) return 'steps.unfinishedQuestion';
    return settings.results_shown === 'after_last_attempt' && !settings.max_attempts ? 'tests.resultsNeedLimit' : null;
  },
  input: ({ title, settings, questions: asked }) => ({
    title: title.trim(),
    settings: chosen({
      max_attempts: settings.max_attempts,
      results_shown: settings.results_shown,
      drawn_from: settings.drawn_from?.deck_id ? chosen(settings.drawn_from) : undefined,
    }),
    questions: asked,
  }),
};
