import type { ConditionInput, PlanRequest, StepInput, UnitInput } from '../api/teaching';
import type { About, StepDraft, StepKind } from '../steps/base';
import type { TranslationKey } from '../i18n';
import type { Classroom, ClassUnit, Condition, Curriculum, Step, StepSettings, UnitOpening } from '../types';
import { DEFAULT_CLASS_EXERCISES } from '../exercises/registry';
import { deviceTimeZone, inputWhen, parseWhen } from './when';

/** A unit while its teacher edits it; `opens_at` as it is typed. */
export type UnitDraft = {
  title: string;
  opening: UnitOpening;
  opens_at: string;
  characters: string[];
  after: ConditionInput[];
};

/** What every step has besides what its kind keeps. */
export type Waits = { opens_at: string; after: ConditionInput[] };

const waitsFor = (after: Condition[] | undefined): ConditionInput[] =>
  (after ?? []).map(({ unit_id, step_id, handed_in }) => ({ unit_id, step_id, handed_in }));

export const unitDraft = (unit: ClassUnit | null): UnitDraft => ({
  title: unit?.title ?? '',
  opening: unit?.opening ?? 'now',
  opens_at: inputWhen(unit?.opens_at),
  characters: unit?.characters ?? [],
  after: waitsFor(unit?.after),
});

export function unitProblem(draft: UnitDraft): TranslationKey | null {
  if (!draft.title.trim()) return 'curriculum.needTitle';
  return draft.opening === 'at' && parseWhen(draft.opens_at) === null ? 'curriculum.needDate' : null;
}

export const unitInput = (draft: UnitDraft): UnitInput => ({
  title: draft.title.trim(),
  opening: draft.opening,
  opens_at: draft.opening === 'at' ? parseWhen(draft.opens_at) : null,
  characters: draft.characters.length > 0 ? draft.characters : null,
  after: draft.after,
});

export const stepDraft = (step: Step): StepDraft & Waits => ({
  title: step.title,
  settings: step.settings,
  deck_id: step.deck_id,
  assignment_id: step.assignment_id,
  test_id: step.test_id,
  file_id: step.file?.id ?? null,
  opens_at: inputWhen(step.opens_at),
  after: waitsFor(step.after),
});

export function stepProblem(kind: StepKind, draft: StepDraft & Waits): TranslationKey | null {
  return kind.problem(draft) ?? (draft.opens_at.trim() && parseWhen(draft.opens_at) === null ? 'curriculum.needDate' : null);
}

export const stepInput = (kind: StepKind, draft: StepDraft & Waits): StepInput => ({
  ...kind.input(draft),
  kind: kind.key,
  opens_at: parseWhen(draft.opens_at),
  after: draft.after,
});

/** `list` with one moved up (-1) or down (1). */
export function moved<T>(list: T[], index: number, by: -1 | 1): T[] {
  const to = index + by;
  if (to < 0 || to >= list.length) return list;
  const next = [...list];
  [next[index], next[to]] = [next[to], next[index]];
  return next;
}

/** Whether every lesson named has left the deck; `known` null is not known yet. */
export function lessonsGone(lessonKeys: string[] | null | undefined, known: ReadonlySet<string> | null): boolean {
  return known !== null && Boolean(lessonKeys?.length) && !lessonKeys!.some((key) => known.has(key));
}

/**
 * What comes before a unit, or before one of its steps, and so can be waited
 * for: units and those of their steps that somebody can finish.
 */
export function earlier(units: ClassUnit[], unitId: string | null, stepId?: string | null): ClassUnit[] {
  const at = unitId === null ? units.length : units.findIndex((unit) => unit.id === unitId);
  const before = units.slice(0, at);
  if (stepId === undefined) return before;
  const own = units[at];
  const place = stepId === null ? own.items.length : own.items.findIndex((step) => step.id === stepId);
  return [...before, { ...own, items: own.items.slice(0, place) }];
}

/** What work of a unit is called before the unit's title, if it has such work named after it. */
function prefixOf(unit: ClassUnit, kind: string): string | null {
  const end = `: ${unit.title}`;
  const named = unit.items.find((step) => step.kind === kind && step.title.endsWith(end) && step.title.length > end.length);
  return named ? named.title.slice(0, -end.length) : null;
}

/** What the exercises of a unit start from: the class's course and the unit's kanji. */
export function aboutUnit(room: Classroom | undefined, unit: ClassUnit | null): About {
  const characters = unit?.characters ?? [];
  return {
    deck_id: room?.ordering?.deck_id ?? unit?.items.find((one) => one.deck_id)?.deck_id ?? null,
    settings: characters.length > 0 ? { characters, readable_to: characters[characters.length - 1] } : {},
  };
}

/**
 * One more unit in the pattern of the last: the next of the kanji not planned
 * yet, as many as it has, at the same distance, with the same exercises. Null
 * when there is nothing to go on.
 */
export function nextUnit(room: Classroom, units: ClassUnit[], unplanned: string[]): PlanRequest | null {
  if (!room.ordering || unplanned.length === 0) return null;
  const last = [...units].reverse().find((unit) => unit.characters?.length);
  const steps = (last?.items ?? []).filter((step) => step.kind === 'exercise' && step.deck_id === room.ordering!.deck_id);
  const lessons = steps.find((step) => step.settings.lesson_keys?.length)?.settings.lesson_keys;
  const dates = units.flatMap((unit) => (unit.opens_at ? [Date.parse(unit.opens_at)] : [])).sort((a, b) => a - b);
  const latest = dates[dates.length - 1];
  const gap = dates.length > 1 ? latest - dates[dates.length - 2] : 0;
  return {
    deck_id: room.ordering.deck_id,
    characters: unplanned,
    pace: lessons ? 'lessons' : 'characters',
    size: lessons?.length ?? last?.characters?.length ?? 10,
    opening: latest === undefined ? 'later' : 'at',
    first_at: latest === undefined ? null : new Date(latest + (gap || 7 * 86_400_000)).toISOString(),
    weekdays: [],
    time_zone: deviceTimeZone(),
    exercises: last ? steps.map((step) => step.settings.mode ?? null) : [...DEFAULT_CLASS_EXERCISES],
    readable: last ? steps.some((step) => step.settings.readable_to) : true,
    homework: last ? prefixOf(last, 'homework') : null,
    limit: 1,
  };
}

/** Queued when a student marks a step (`backend/app/models/sync.py`). */
export const MARK_OP = 'step.marked';

export type WorkRef = { assignmentId?: string; testId?: string; unitId?: string };

/**
 * Whether nobody can start this homework or test yet: in each of its classes it
 * waits (or, new, is about to go) in a unit without a date. Until such a unit
 * is scheduled, it does not need a deadline.
 */
export function isWaiting(curricula: Curriculum[], classIds: string[], work: WorkRef): boolean {
  const holds = (unit: ClassUnit) =>
    unit.id === work.unitId ||
    unit.items.some(
      (item) =>
        (work.assignmentId !== undefined && item.assignment_id === work.assignmentId) ||
        (work.testId !== undefined && item.test_id === work.testId),
    );
  return (
    classIds.length > 0 &&
    classIds.every((id) =>
      curricula
        .find((curriculum) => curriculum.classroom_id === id)
        ?.units.some((unit) => unit.opening === 'later' && holds(unit)),
    )
  );
}

export const isDone = (step: Step): boolean => step.total != null && (step.done ?? 0) >= step.total;

/** What waits in the outbox. */
export type Queued = { kind: string; [field: string]: unknown };

/** 1 or 0 by step, the last word on each. */
export const marksOf = (waiting: Queued[]): Map<string, number> =>
  new Map(waiting.flatMap((op) => (op.kind === MARK_OP ? [[op.step_id as string, op.done ? 1 : 0] as const] : [])));

/** Steps the student marked as done or not, which the server has not heard of yet; the last word counts. */
export function withMarks(curriculum: Curriculum, waiting: Queued[]): Curriculum {
  const marks = marksOf(waiting);
  if (marks.size === 0) return curriculum;
  const marked = (step: Step): Step => (marks.has(step.id) ? { ...step, done: marks.get(step.id) } : step);
  return { ...curriculum, units: curriculum.units.map((unit) => ({ ...unit, items: unit.items.map(marked) })) };
}

/** How many of a unit's parts a student has finished; null when none can be. */
export function partsDone(unit: ClassUnit): { done: number; total: number } | null {
  const parts = unit.items.filter((item) => item.total != null || item.is_open === false);
  if (parts.length === 0) return null;
  return { done: parts.filter(isDone).length, total: parts.length };
}

/** A curriculum as an earlier version of the app kept it on the device, in today's shape. */
export function upgraded(curriculum: Curriculum): Curriculum {
  type Old = Partial<Step> & Pick<StepSettings, 'lesson_keys' | 'text' | 'url'>;
  const step = (item: Step): Step => {
    if (item.settings) return item;
    const old = item as Old;
    return {
      ...item,
      kind: item.kind === 'lessons' ? 'exercise' : item.kind,
      deck_title: item.title,
      title: item.kind === 'lessons' ? '' : item.title,
      settings: { lesson_keys: old.lesson_keys, text: old.text, url: old.url },
      is_open: true,
      opens_at: null,
    };
  };
  return { ...curriculum, units: curriculum.units.map((unit) => ({ ...unit, items: unit.items.map(step) })) };
}
