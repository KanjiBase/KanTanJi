import type { StepKind } from './base';

export const test: StepKind = {
  key: 'test',
  labelKey: 'steps.test',
  hintKey: 'steps.testHint',
  finishable: () => true,
  usesDeck: false,
  hasPassMark: false,
  name: (step) => step.title,
  detail: () => null,
  problem: (draft) => (draft.test_id ? null : 'steps.needWork'),
  input: (draft) => ({ test_id: draft.test_id }),
};
