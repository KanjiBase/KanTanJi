import type { QuestionDraft, StepInput } from '../api/teaching';
import type { TranslationKey } from '../i18n';
import type { Lesson, Step, StepSettings } from '../types';
import { titleOf } from '../lib/languages';

/**
 * What a kind of step has to say about itself. Twin of `backend/app/steps/`,
 * which checks what is saved.
 *
 * A new one is a module here, a line in `registry.ts`, and its editor in
 * `editors.tsx` and what a student gets of it in `views.tsx`. Nothing else may branch on a step's
 * kind. The check scripts load these in Node, which cannot read JSX, so
 * nothing here may import a component.
 */

/** A step while its teacher edits it. Dates as they are typed. */
export type StepDraft = {
  title: string;
  settings: StepSettings;
  deck_id: string | null;
  assignment_id: string | null;
  test_id: string | null;
  file_id: string | null;
  /** Of a part that has questions of its own. */
  questions?: QuestionDraft[];
};

/** What it can be a step of. */
export type StepPlace = 'unit' | 'homework' | 'test';

/** What new exercises are about, from where they are added. */
export type About = { deck_id: string | null; settings: StepSettings };

export type Say = {
  t: (key: TranslationKey, params?: Record<string, string | number>) => string;
  language: string;
  /** Of the decks at hand, by deck id. */
  lessons?: Record<string, Lesson[]>;
};

export type StepKind = {
  key: string;
  labelKey: TranslationKey;
  hintKey: TranslationKey;
  /** Where it is offered. */
  places: readonly StepPlace[];
  /**
   * What a new one starts as. It may be another kind: an exercise in a test
   * becomes the questions it asks, and questions in a unit come as homework.
   */
  start?(place: StepPlace, about: About): Partial<StepDraft> & { kind?: string };
  /** Whether a student can be done with it, so that something can wait for it. */
  finishable(step: Step): boolean;
  /** Whether it is about words of a deck. */
  usesDeck: boolean;
  /** Whether handing it in is not enough to be done with it. */
  hasPassMark: boolean;
  /** How it is called in a list. */
  name(step: Step, say: Say): string;
  /** A few quiet words after the name. */
  detail(step: Step, say: Say): string | null;
  /** Why a draft cannot be saved yet; the server refuses these too. */
  problem(draft: StepDraft): TranslationKey | null;
  /** The draft as the server takes it. */
  input(draft: StepDraft): Omit<StepInput, 'kind'>;
};

export const deckName = (step: Step, language: string) =>
  titleOf({ title: step.deck_title, titles: step.deck_titles }, language);

/** Only what was chosen: what is empty limits nothing. */
export function chosen(settings: StepSettings): StepSettings {
  return Object.fromEntries(
    Object.entries(settings).filter(
      ([, value]) =>
        value !== null && value !== undefined && value !== '' &&
        !(Array.isArray(value) && value.length === 0) &&
        !(typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 0),
    ),
  );
}
