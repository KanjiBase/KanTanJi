import { myStatsKey } from '../offline/cache';
import { cached } from '../offline/cached';
import * as storage from '../offline/storage';
import { isNarrowed, type ReportFilter } from '../lib/statsFilter';
import type { StatsReport, TestStats } from '../types';
import { ApiError, apiRequest } from './client';

/** Days a report looks back over; 0 = all time. */
export type StatsWindow = 7 | 30 | 90 | 365 | 0;

/** Every period the server offers, shortest first. */
export const STATS_WINDOWS: StatsWindow[] = [7, 30, 90, 365, 0];

export type StatsQuery = { days: number } & Partial<Omit<ReportFilter, 'days' | 'kind'>>;
/** Your own progress can also be limited to what a class of yours studies, unless a deck is chosen. */
export type MyStatsQuery = StatsQuery & { classroomId?: string | null };

function query({ days, deckId, classroomId, lesson, mode, skill, source, tags }: MyStatsQuery): string {
  const params = new URLSearchParams({ days: String(days) });
  if (deckId) params.set('deck_id', deckId);
  else if (classroomId) params.set('classroom_id', classroomId);
  if (lesson) params.set('lesson', lesson);
  if (mode) params.set('mode', mode);
  if (skill) params.set('skill', skill);
  if (source) params.set('source', source);
  for (const tag of tags ?? []) params.append('tag', tag);
  return params.toString();
}

/**
 * The signed-in learner's own statistics (*My progress*).
 *
 * Each view (a period, with or without one deck) is saved on the device as it
 * arrives, so it can be shown offline; when the server cannot be reached at
 * all, the saved copy is returned instead. One narrowed further is not saved:
 * there are too many, and an unfiltered copy must not pass for it.
 */
export function fetchMyStats(q: MyStatsQuery, signal?: AbortSignal): Promise<StatsReport> {
  const fetched = () => apiRequest<StatsReport>(`/stats/me?${query(q)}`, { signal });
  return isNarrowed(q) ? fetched() : cached(myStatsKey(q.days, q), fetched);
}

/** A view of *My progress* as the device saved it, with when; null if it never was. */
export async function savedMyStats(q: MyStatsQuery): Promise<{ report: StatsReport; savedAt: number } | null> {
  if (isNarrowed(q)) return null;
  const local = await storage.read<StatsReport>(myStatsKey(q.days, q));
  return local ? { report: local.data, savedAt: local.savedAt } : null;
}

/**
 * Save *My progress* for every period, across all decks and for the class being
 * studied for (if any) — the sync's part, so the page opens offline on whatever
 * period is chosen. One deck's views are saved only when opened (see
 * `fetchMyStats`): every deck times every period would be too many requests for
 * each sync.
 *
 * One at a time, to be gentle on the server: each is a handful of queries over
 * every answer the learner has given. A report the server cannot make (an
 * error, not a lost connection) is skipped, so it cannot fail the whole sync.
 */
export async function refreshMyStats(classroomId: string | null): Promise<void> {
  const views: MyStatsQuery[] = STATS_WINDOWS.flatMap((days) =>
    classroomId ? [{ days }, { days, classroomId }] : [{ days }],
  );
  for (const view of views) {
    const store = storage.currentStore();
    try {
      const report = await apiRequest<StatsReport>(`/stats/me?${query(view)}`);
      await storage.write(myStatsKey(view.days, view), report, null, store);
    } catch (error) {
      if (error instanceof ApiError && (error.isNetworkError || error.status === 401)) throw error;
    }
  }
}

/** A class, for its teacher: every current member since they joined. */
export function fetchClassroomStats(
  classroomId: string,
  q: StatsQuery,
  signal?: AbortSignal,
): Promise<StatsReport> {
  return apiRequest<StatsReport>(`/stats/classrooms/${encodeURIComponent(classroomId)}?${query(q)}`, {
    signal,
  });
}

/** One student of a class, for its teacher. */
export function fetchStudentStats(
  classroomId: string,
  studentId: string,
  q: StatsQuery,
  signal?: AbortSignal,
): Promise<StatsReport> {
  return apiRequest<StatsReport>(
    `/stats/classrooms/${encodeURIComponent(classroomId)}/students/${encodeURIComponent(studentId)}?${query(q)}`,
    { signal },
  );
}

/** A test's question analysis, for its author. */
export function fetchTestStats(testId: string, signal?: AbortSignal): Promise<TestStats> {
  return apiRequest<TestStats>(`/stats/tests/${encodeURIComponent(testId)}`, { signal });
}
