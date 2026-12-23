import { DEFAULT_MODE, getExercise } from '../exercises/registry';
import { lessonNameOf } from '../lib/languages';
import { spanOf } from '../lib/characters';
import { chosen, deckName, type StepKind } from './base';

export const exercise: StepKind = {
  key: 'exercise',
  labelKey: 'steps.exercise',
  hintKey: 'steps.exerciseHint',
  places: ['unit', 'homework', 'test'],
  start: (place, { deck_id, settings }) =>
    place === 'test'
      ? { kind: 'questions', settings: { drawn_from: { deck_id, mode: DEFAULT_MODE, ...settings } } }
      : { deck_id, settings: place === 'homework' ? { mode: DEFAULT_MODE, ...settings } : settings },
  finishable: () => true,
  usesDeck: true,
  hasPassMark: false,
  name: (step, { t }) => {
    const named = step.settings.mode ? getExercise(step.settings.mode) : undefined;
    return step.title || (named ? t(named.labelKey) : t('steps.anyExercise'));
  },
  detail: (step, { t, language, lessons }) => {
    const { characters, lesson_keys: keys, word_ids: words } = step.settings;
    if (words?.length) return t('steps.words', { count: words.length });
    const all = step.deck_id ? lessons?.[step.deck_id] : undefined;
    if (characters?.length) return spanOf(characters, all?.flatMap((lesson) => lesson.kanji));
    if (!keys?.length) return deckName(step, language);
    const named = (all ?? []).filter((lesson) => keys.includes(lesson.key));
    if (named.length === 0) return t('decks.lessonCount', { count: keys.length });
    return named.length > 3
      ? `${lessonNameOf(named[0], language)} – ${lessonNameOf(named[named.length - 1], language)}`
      : named.map((lesson) => lessonNameOf(lesson, language)).join(', ');
  },
  problem: (draft) => (draft.deck_id ? null : 'steps.needDeck'),
  input: (draft) => ({ title: draft.title.trim(), deck_id: draft.deck_id, settings: chosen(draft.settings) }),
};
