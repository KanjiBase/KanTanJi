import type { StatsReport, TestStats } from '../types';
import { apiRequest } from './client';

/** Days a report looks back over; 0 = all time. */
export type StatsWindow = 7 | 30 | 90 | 365 | 0;

export type StatsQuery = { days: StatsWindow; deckId?: string | null };

function query({ days, deckId }: StatsQuery): string {
  const params = new URLSearchParams({ days: String(days) });
  if (deckId) params.set('deck_id', deckId);
  return params.toString();
}

/** The signed-in learner's own statistics. */
export function fetchMyStats(q: StatsQuery, signal?: AbortSignal): Promise<StatsReport> {
  return apiRequest<StatsReport>(`/stats/me?${query(q)}`, { signal });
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
