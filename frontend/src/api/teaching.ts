import { HOMEWORK_KEY, TESTS_KEY } from '../offline/cache';
import { cached } from '../offline/cached';
import type {
  Assignment,
  AssignmentKind,
  Classroom,
  ClassroomDetail,
  QuizSession,
  Test,
  TestForStudent,
  TestForTeacher,
} from '../types';
import { apiRequest } from './client';

// --- classrooms ------------------------------------------------------------
export async function listClassrooms(signal?: AbortSignal): Promise<Classroom[]> {
  const response = await apiRequest<{ classrooms: Classroom[] }>('/classrooms', { signal });
  return response.classrooms;
}

export function fetchClassroom(id: string, signal?: AbortSignal): Promise<ClassroomDetail> {
  return apiRequest<ClassroomDetail>(`/classrooms/${encodeURIComponent(id)}`, { signal });
}

export function createClassroom(name: string, description = ''): Promise<Classroom> {
  return apiRequest<Classroom>('/classrooms', { method: 'POST', body: { name, description } });
}

export function joinClassroom(joinCode: string): Promise<Classroom> {
  return apiRequest<Classroom>('/classrooms/join', {
    method: 'POST',
    body: { join_code: joinCode },
  });
}

export type ClassroomPatch = {
  name?: string;
  description?: string;
  archived?: boolean;
  regenerate_code?: boolean;
};

export function updateClassroom(id: string, patch: ClassroomPatch): Promise<Classroom> {
  return apiRequest<Classroom>(`/classrooms/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: patch,
  });
}

export function deleteClassroom(id: string): Promise<void> {
  return apiRequest<void>(`/classrooms/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function leaveClassroom(id: string): Promise<void> {
  return apiRequest<void>(`/classrooms/${encodeURIComponent(id)}/leave`, { method: 'DELETE' });
}

export function removeMember(classroomId: string, studentId: string): Promise<void> {
  return apiRequest<void>(
    `/classrooms/${encodeURIComponent(classroomId)}/members/${encodeURIComponent(studentId)}`,
    { method: 'DELETE' },
  );
}

export function shareDeck(classroomId: string, deckId: string): Promise<void> {
  return apiRequest<void>(
    `/classrooms/${encodeURIComponent(classroomId)}/decks/${encodeURIComponent(deckId)}`,
    { method: 'PUT' },
  );
}

export function unshareDeck(classroomId: string, deckId: string): Promise<void> {
  return apiRequest<void>(
    `/classrooms/${encodeURIComponent(classroomId)}/decks/${encodeURIComponent(deckId)}`,
    { method: 'DELETE' },
  );
}

// --- tests -----------------------------------------------------------------
export type QuestionDraft = {
  answer_type: 'choice' | 'text';
  prompt: string;
  prompt_note: string;
  expected_text: string | null;
  points: number;
  options: { text: string; is_correct: boolean }[];
};

/** Your own tests, each carrying how your classes are doing on it. */
export function listTests(signal?: AbortSignal): Promise<TestForTeacher[]> {
  return apiRequest<TestForTeacher[]>('/tests', { signal });
}

export function fetchTest(id: string, signal?: AbortSignal): Promise<Test> {
  return apiRequest<Test>(`/tests/${encodeURIComponent(id)}`, { signal });
}

export type TestDraft = {
  title: string;
  description: string;
  /** Empty saves it as a template. */
  classroom_ids: string[];
  /** ISO timestamp, or null to open it straight away. */
  available_from: string | null;
  questions: QuestionDraft[];
};

export function createTest(input: TestDraft): Promise<Test> {
  return apiRequest<Test>('/tests', { method: 'POST', body: input });
}

export function updateTest(id: string, input: Partial<TestDraft>): Promise<Test> {
  return apiRequest<Test>(`/tests/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    // `available_from: null` is ambiguous over the wire — "leave it" or "clear
    // it" — so the intent is sent explicitly rather than inferred.
    body: {
      ...input,
      clear_available_from: 'available_from' in input && input.available_from === null,
    },
  });
}

/** Tests set for a class this student is in, answer keys stripped. */
/** Tests set for you. Kept on the device so the list shows offline, closed. */
export function listAvailableTests(signal?: AbortSignal): Promise<TestForStudent[]> {
  return cached(TESTS_KEY, () => apiRequest<TestForStudent[]>('/tests/available', { signal }));
}

/** Sit a test directly, outside any homework. */
export function startTestAttempt(testId: string): Promise<QuizSession> {
  return apiRequest<QuizSession>(`/tests/${encodeURIComponent(testId)}/attempts`, {
    method: 'POST',
  });
}

export function deleteTest(id: string): Promise<void> {
  return apiRequest<void>(`/tests/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

// --- homework --------------------------------------------------------------
export async function listAssignments(
  classroomId?: string,
  signal?: AbortSignal,
): Promise<Assignment[]> {
  const query = classroomId ? `?classroom_id=${encodeURIComponent(classroomId)}` : '';
  const fetchAll = async () =>
    (await apiRequest<{ assignments: Assignment[] }>(`/assignments${query}`, { signal }))
      .assignments;
  // Only the unfiltered list — "all my homework" — is kept on the device; it
  // is what the Homework page shows, and what deck homework is started from
  // offline.
  return classroomId ? fetchAll() : cached(HOMEWORK_KEY, fetchAll);
}

export type AssignmentDraft = {
  title: string;
  instructions: string;
  kind: AssignmentKind;
  deck_id?: string | null;
  mode?: string | null;
  question_count?: number | null;
  /** Course decks: lessons to cover (null = all) and the word level (null = all). */
  lesson_keys?: string[] | null;
  max_level?: number | null;
  test_id?: string | null;
  due_at?: string | null;
  min_pass_rate: number;
};

export function createAssignment(
  classroomId: string,
  input: AssignmentDraft,
): Promise<Assignment> {
  return apiRequest<Assignment>(
    `/classrooms/${encodeURIComponent(classroomId)}/assignments`,
    { method: 'POST', body: input },
  );
}

export function deleteAssignment(id: string): Promise<void> {
  return apiRequest<void>(`/assignments/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

/** Starts an attempt and returns the quiz session to sit. */
export function startAttempt(assignmentId: string): Promise<QuizSession> {
  return apiRequest<QuizSession>(
    `/assignments/${encodeURIComponent(assignmentId)}/attempts`,
    { method: 'POST' },
  );
}
