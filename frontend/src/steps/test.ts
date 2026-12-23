import type { StepKind } from './base';

export const test: StepKind = {
  key: 'test',
  labelKey: 'steps.test',
  hintKey: 'steps.testHint',
  places: ['unit', 'homework'],
  finishable: () => true,
  usesDeck: false,
  hasPassMark: false,
  name: (step) => step.title,
  detail: (step, { t }) => (step.question_count != null ? t('steps.questionsCount', { count: step.question_count }) : null),
  problem: (draft) => (draft.test_id ? null : 'steps.needWork'),
  input: (draft) => ({ test_id: draft.test_id }),
};
