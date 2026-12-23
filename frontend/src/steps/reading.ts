import { chosen, type StepKind } from './base';

export const reading: StepKind = {
  key: 'reading',
  labelKey: 'steps.reading',
  hintKey: 'steps.readingHint',
  places: ['unit', 'homework', 'test'],
  finishable: (step) => Boolean(step.settings.mark),
  usesDeck: false,
  hasPassMark: false,
  name: (step, { t }) => step.title || t('steps.reading'),
  detail: (step) => (step.title ? null : `${(step.settings.text ?? '').trim().slice(0, 12)}…`),
  problem: ({ settings }) => (settings.text?.trim() ? null : 'steps.needText'),
  input: ({ title, settings }) => ({
    title: title.trim(),
    settings: chosen({ text: settings.text?.trim(), mark: settings.mark || undefined }),
  }),
};
