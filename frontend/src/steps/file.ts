import { sizeOf } from '../lib/files';
import { chosen, type StepKind } from './base';

export const file: StepKind = {
  key: 'file',
  labelKey: 'steps.file',
  hintKey: 'steps.fileHint',
  places: ['unit', 'homework', 'test'],
  finishable: (step) => Boolean(step.settings.mark),
  usesDeck: false,
  hasPassMark: false,
  name: (step, { t }) => step.title || step.file?.name || t('steps.file'),
  detail: (step) => (step.file ? sizeOf(step.file.size) : null),
  problem: (draft) => (draft.file_id ? null : 'steps.needFile'),
  input: ({ title, settings, file_id }) => ({
    title: title.trim(),
    file_id,
    settings: chosen({ text: settings.text?.trim(), mark: settings.mark || undefined }),
  }),
};
