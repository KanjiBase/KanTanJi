import { linkOf, linkOk } from '../lib/links';
import { chosen, type StepKind } from './base';

export const note: StepKind = {
  key: 'note',
  labelKey: 'steps.note',
  hintKey: 'steps.noteHint',
  places: ['unit', 'homework', 'test'],
  finishable: (step) => Boolean(step.settings.mark),
  usesDeck: false,
  hasPassMark: false,
  name: (step, { t }) => step.title || step.settings.text?.split('\n')[0] || step.settings.url || t('steps.note'),
  detail: () => null,
  problem: ({ title, settings }) => {
    const link = linkOf(settings.url ?? '');
    if (!title.trim() && !settings.text?.trim() && !link) return 'curriculum.needNote';
    return link && !linkOk(link) ? 'curriculum.badLink' : null;
  },
  input: ({ title, settings }) => ({
    title: title.trim(),
    settings: chosen({ text: settings.text?.trim(), url: linkOf(settings.url ?? ''), mark: settings.mark || undefined }),
  }),
};
