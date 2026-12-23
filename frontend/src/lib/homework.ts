import type { Assignment, WorkPart } from '../types';
import { isDone, marksOf, type Queued } from './curriculum';
import { isPast } from './when';

/** Homework as a version of the app from before it had parts kept it on the device, in today's shape. */
export function upgradedHomework(item: Assignment): Assignment {
  if (item.parts) return item;
  const old = item as Assignment & Partial<WorkPart> & Record<string, unknown>;
  const { mode, question_count, lesson_keys, max_level, labels, meaning_languages } = old as WorkPart['settings'];
  const part: WorkPart = {
    // The server takes an attempt that names no part for the only one.
    id: '',
    kind: old.deck_id ? 'exercise' : 'test',
    title: (old.test_title as string | null) ?? '',
    settings: old.deck_id ? { mode, question_count, lesson_keys, max_level, labels, meaning_languages } : {},
    is_open: true,
    opens_at: null,
    deck_id: old.deck_id ?? null,
    deck_title: old.deck_title ?? '',
    deck_titles: old.deck_titles,
    available: true,
    assignment_id: null,
    test_id: old.test_id ?? null,
    due_at: null,
    done: item.my_submission?.passed ? 1 : 0,
    total: 1,
    questions: [],
    release: old.release,
  };
  return { ...item, parts: [part], pass_rule: 'each', in_order: false };
}

/** With what the student marked as done or not and the server has not heard of yet. */
export function withHomeworkMarks(homework: Assignment[], waiting: Queued[]): Assignment[] {
  const marks = marksOf(waiting);
  if (marks.size === 0) return homework;
  return homework.map((item) => ({
    ...item,
    parts: item.parts.map((part) => (marks.has(part.id) ? { ...part, done: marks.get(part.id) } : part)),
  }));
}

/** How many of its parts a student is done with, of those that can be done. */
export function homeworkDone({ parts }: Assignment): { done: number; total: number } {
  const counted = parts.filter((part) => part.total != null || part.is_open === false);
  return { done: counted.filter(isDone).length, total: counted.length };
}

/** Whether a paper's answers are out, so that nobody may start it any more (the server refuses too). */
export const answersOut = (homework: Pick<Assignment, 'due_at'>, part: Pick<WorkPart, 'release'>): boolean =>
  part.release?.rule === 'on_close' && isPast(homework.due_at);

/** What a student has to do next: the first by its deadline that is open, not done and not past it. */
export function nextHomework(all: Assignment[], classroomId: string | null, now: number): Assignment | null {
  const open = all.filter((item) => {
    // The teacher's own list has everybody's results instead.
    if (item.submissions || isPast(item.due_at, now)) return false;
    if (classroomId && !item.classroom_ids?.includes(classroomId)) return false;
    const { done, total } = homeworkDone(item);
    return done < total;
  });
  const deadline = (item: Assignment) => (item.due_at ? Date.parse(item.due_at) : Infinity);
  return open.sort((a, b) => (deadline(a) < deadline(b) ? -1 : 1))[0] ?? null;
}
