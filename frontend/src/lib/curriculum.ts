import type { UnitInput, UnitItemInput } from '../api/teaching';
import type { ClassUnit, Curriculum, UnitItem, UnitOpening } from '../types';
import { inputWhen, parseWhen } from './when';

/** An item while its teacher edits it: `lesson_keys` empty is the whole deck. */
export type ItemDraft = Omit<UnitItem, 'lesson_keys' | 'url'> & { lesson_keys: string[]; url: string };

/** A unit while its teacher edits it; `opens_at` as it is typed. */
export type UnitDraft = { title: string; opening: UnitOpening; opens_at: string; items: ItemDraft[] };

export function draftOf(unit: ClassUnit | null): UnitDraft {
  return {
    title: unit?.title ?? '',
    opening: unit?.opening ?? 'now',
    opens_at: inputWhen(unit?.opens_at),
    items: (unit?.items ?? []).map((item) => ({
      ...item,
      lesson_keys: item.lesson_keys ?? [],
      url: item.url ?? '',
    })),
  };
}

/** `list` with one moved up (-1) or down (1). */
export function moved<T>(list: T[], index: number, by: -1 | 1): T[] {
  const to = index + by;
  if (to < 0 || to >= list.length) return list;
  const next = [...list];
  [next[index], next[to]] = [next[to], next[index]];
  return next;
}

/** Whether every lesson named has left the deck; `known` null is not known yet. */
export function lessonsGone(lessonKeys: string[] | null, known: ReadonlySet<string> | null): boolean {
  return known !== null && Boolean(lessonKeys?.length) && !lessonKeys!.some((key) => known.has(key));
}

const linkOk = (url: string) => /^https?:\/\//i.test(url);

/** What is typed as a link: with `https://` when it was left out. */
export function linkOf(typed: string): string | null {
  const url = typed.trim();
  if (!url) return null;
  return linkOk(url) || /^[a-z][a-z0-9+.-]*:/i.test(url) ? url : `https://${url}`;
}

export type DraftProblem = 'title' | 'when' | 'note' | 'link' | 'lessons';

/** Why a draft cannot be saved yet; the server refuses these too. */
export function draftProblem(
  draft: UnitDraft,
  lessons: Record<string, ReadonlySet<string>>,
): DraftProblem | null {
  if (!draft.title.trim()) return 'title';
  if (draft.opening === 'at' && parseWhen(draft.opens_at) === null) return 'when';
  for (const item of draft.items) {
    if (item.kind === 'note') {
      if (!item.title.trim() && !item.text.trim() && !item.url.trim()) return 'note';
      const link = linkOf(item.url);
      if (link && !linkOk(link)) return 'link';
    }
    if (item.kind === 'lessons' && lessonsGone(item.lesson_keys, lessons[item.deck_id!] ?? null)) return 'lessons';
  }
  return null;
}

/**
 * The draft as the server takes it. It refuses a lesson the deck does not
 * have, so those are left out; lessons left with none are not the whole deck,
 * and have to be settled first (`draftProblem`).
 */
export function unitToSave(draft: UnitDraft, lessons: Record<string, ReadonlySet<string>>): UnitInput {
  return {
    title: draft.title.trim(),
    opening: draft.opening,
    opens_at: draft.opening === 'at' ? parseWhen(draft.opens_at) : null,
    items: draft.items.map((item): UnitItemInput => {
      switch (item.kind) {
        case 'lessons': {
          const known = lessons[item.deck_id!];
          const keys = known ? item.lesson_keys.filter((key) => known.has(key)) : item.lesson_keys;
          return { kind: 'lessons', deck_id: item.deck_id, lesson_keys: keys.length > 0 ? keys : null };
        }
        case 'homework':
          return { kind: 'homework', assignment_id: item.assignment_id };
        case 'test':
          return { kind: 'test', test_id: item.test_id };
        default:
          return { kind: 'note', title: item.title.trim(), text: item.text.trim(), url: linkOf(item.url) };
      }
    }),
  };
}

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

/** How many of a unit's parts a student has finished; null when none can be. */
export function partsDone(unit: ClassUnit): { done: number; total: number } | null {
  const parts = unit.items.filter((item) => item.total != null);
  if (parts.length === 0) return null;
  return { done: parts.filter((item) => (item.done ?? 0) >= item.total!).length, total: parts.length };
}
