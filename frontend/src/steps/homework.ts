import type { StepKind } from './base';

export const homework: StepKind = {
  key: 'homework',
  labelKey: 'steps.homework',
  hintKey: 'steps.homeworkHint',
  places: ['unit'],
  finishable: () => true,
  usesDeck: false,
  hasPassMark: true,
  name: (step) => step.title,
  detail: () => null,
  problem: (draft) => (draft.assignment_id ? null : 'steps.needWork'),
  input: (draft) => ({ assignment_id: draft.assignment_id }),
};
