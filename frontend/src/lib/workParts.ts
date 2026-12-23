import type { PartInput } from '../api/teaching';
import type { About, StepDraft, StepKind, StepPlace } from '../steps/base';
import { getKind } from '../steps/registry';
import type { ClassFile, DeckMeta, FileOfStep, Step, WorkPart } from '../types';
import { questionDraft } from './questions';

/** A part of homework or a test while its teacher edits it. */
export type PartDraft = StepDraft & {
  /** Tells it from the others on the page. */
  key: string;
  /** Of one that is saved already. */
  id: string | null;
  kind: string;
};

let made = 0;
const newKey = () => `new-${(made += 1)}`;

export const BLANK: StepDraft = { title: '', settings: {}, deck_id: null, assignment_id: null, test_id: null, file_id: null };

/** `copy`: for something new, so without the ids. */
export const partDraft = (part: WorkPart, copy = false): PartDraft => ({
  key: copy ? newKey() : part.id,
  id: copy ? null : part.id,
  kind: part.kind,
  title: part.title,
  settings: part.settings,
  deck_id: part.deck_id,
  assignment_id: null,
  test_id: part.test_id,
  file_id: part.file?.id ?? null,
  questions: part.questions.map(questionDraft),
});

export const newPart = (kind: StepKind, place: StepPlace, about: About): PartDraft => ({
  ...BLANK, kind: kind.key, ...kind.start?.(place, about), key: newKey(), id: null,
});

export const duplicated = (part: PartDraft): PartDraft => ({ ...part, key: newKey(), id: null });

export const partInput = (part: PartDraft): PartInput => {
  const kind = getKind(part.kind);
  return {
    // One of a kind newer than this app goes back as it came.
    ...(kind ? kind.input(part) : { title: part.title, settings: part.settings, deck_id: part.deck_id, test_id: part.test_id, file_id: part.file_id }),
    kind: part.kind,
    ...(part.id ? { id: part.id } : {}),
  };
};

/** The draft as a saved step would be, to show it in a line. */
export const asStep = (part: PartDraft, decks: DeckMeta[], files: (ClassFile | FileOfStep)[], tests: { id: string; title: string }[]): Step => {
  const deck = decks.find((one) => one.id === part.deck_id);
  return {
    id: part.key,
    kind: part.kind,
    title: tests.find((one) => one.id === part.test_id)?.title ?? part.title,
    settings: part.settings,
    is_open: true,
    opens_at: null,
    deck_id: part.deck_id,
    deck_title: deck?.title ?? '',
    deck_titles: deck?.titles,
    available: true,
    file: files.find((one) => one.id === part.file_id),
    assignment_id: null,
    test_id: part.test_id,
    due_at: null,
    question_count: part.questions?.length ?? null,
  };
};
