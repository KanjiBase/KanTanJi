import { CLASSES_KEY, curriculumKey, HOMEWORK_KEY, TESTS_KEY } from '../offline/cache';
import type { CopyPlan, copyToSave } from '../lib/copyClass';
import { cached } from '../offline/cached';
import type {
  AcceptedAnswer,
  Assignment,
  AttemptRecord,
  Classroom,
  Condition,
  ClassroomDetail,
  Curriculum,
  MyResults,
  QuizSession,
  ResultsShown,
  Test,
  TestForStudent,
  TestForTeacher,
  StepSettings,
  UnitOpening,
  PassRule,
  PublicClass,
} from '../types';
import { upgradedHomework } from '../lib/homework';
import { apiRequest } from './client';

// --- classrooms ------------------------------------------------------------
/** Classes you teach, or are in; kept on the device, so there offline too. */
export function listClassrooms(signal?: AbortSignal): Promise<Classroom[]> {
  return cached(CLASSES_KEY, async () => {
    const response = await apiRequest<{ classrooms: Classroom[] }>('/classrooms', { signal });
    return response.classrooms;
  });
}

export function fetchClassroom(id: string, signal?: AbortSignal): Promise<ClassroomDetail> {
  return apiRequest<ClassroomDetail>(`/classrooms/${encodeURIComponent(id)}`, { signal });
}

export type NewClassroom = {
  name: string;
  description: string;
  meaning_language: string;
  /** Whose order of kanji it follows. */
  ordering?: OrderingInput | null;
  /** The units to start with. */
  plan?: PlanRequest | null;
};

export function createClassroom(input: NewClassroom): Promise<Classroom> {
  return apiRequest<Classroom>('/classrooms', { method: 'POST', body: input });
}

export function joinClassroom(joinCode: string): Promise<Classroom> {
  return apiRequest<Classroom>('/classrooms/join', {
    method: 'POST',
    body: { join_code: joinCode },
  });
}

/** The class of each course, for anyone to join without a code. */
export async function listPublicClasses(signal?: AbortSignal): Promise<PublicClass[]> {
  return (await apiRequest<{ classrooms: PublicClass[] }>('/classrooms/public', { signal })).classrooms;
}

export function enrolInPublicClass(id: string): Promise<Classroom> {
  return apiRequest<Classroom>(`/classrooms/${encodeURIComponent(id)}/enrol`, { method: 'POST' });
}

/**
 * Where you start in a public class; the units before count as known. A unit, or
 * the kanji to start from (the first unit about it); neither is its first unit.
 */
export function setClassStart(id: string, start: { unit_id?: string | null; character?: string }): Promise<Classroom> {
  return apiRequest<Classroom>(`/classrooms/${encodeURIComponent(id)}/start`, { method: 'PUT', body: start });
}

export type ClassroomPatch = {
  /** Replaces the whole of it. */
  ordering?: OrderingInput;
  name?: string;
  description?: string;
  archived?: boolean;
  meaning_language?: string;
  regenerate_code?: boolean;
};

export function updateClassroom(id: string, patch: ClassroomPatch): Promise<Classroom> {
  return apiRequest<Classroom>(`/classrooms/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: patch,
  });
}

/** How a copy's dates move: by whole weeks, by days, to end by a day, or not at all. */
export type CopyMode = 'weekdays' | 'exact' | 'fit' | 'undated';

/** The dates a copy of the class would have; nothing is made yet. Days are `YYYY-MM-DD`. */
export function previewCopy(
  id: string,
  input: { mode: CopyMode; start: string | null; end: string | null; time_zone: string },
): Promise<CopyPlan> {
  return apiRequest<CopyPlan>(`/classrooms/${encodeURIComponent(id)}/copy/preview`, { method: 'POST', body: input });
}

export type CopyClassInput = ReturnType<typeof copyToSave> & {
  name: string;
  description: string;
  meaning_language: string | null;
  /** Homework and tests outside any unit wait in one more, of this title. */
  loose_unit_title: string | null;
  archive_old: boolean;
};

export function copyClass(id: string, input: CopyClassInput): Promise<Classroom> {
  return apiRequest<Classroom>(`/classrooms/${encodeURIComponent(id)}/copy`, { method: 'POST', body: input });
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

// --- a class's curriculum ----------------------------------------------------
/** Kept on the device, so there offline too. */
export function fetchCurriculum(classroomId: string, signal?: AbortSignal): Promise<Curriculum> {
  return cached(curriculumKey(classroomId), () =>
    apiRequest<Curriculum>(`/classrooms/${encodeURIComponent(classroomId)}/curriculum`, { signal }),
  );
}

export type ConditionInput = Pick<Condition, 'unit_id' | 'step_id' | 'handed_in'>;

export type StepInput = {
  kind: string;
  title?: string;
  settings?: StepSettings;
  deck_id?: string | null;
  assignment_id?: string | null;
  test_id?: string | null;
  file_id?: string | null;
  opens_at?: string | null;
  after?: ConditionInput[];
  /** Of a part that has questions of its own. */
  questions?: QuestionDraft[];
};

/** A step of homework or a test; `id` of one it has already, which keeps what was handed in for it. */
export type PartInput = StepInput & { id?: string };

export type UnitInput = {
  title: string;
  opening: UnitOpening;
  opens_at: string | null;
  characters?: string[] | null;
  after?: ConditionInput[];
};

export type OrderingInput = {
  /** Null for none. */
  deck_id: string | null;
  first_character?: string | null;
  last_character?: string | null;
};

/** Units worked out from the order a deck teaches its kanji in. */
export type PlanRequest = {
  deck_id: string;
  first_character?: string | null;
  last_character?: string | null;
  /** Of that range, only these. */
  characters?: string[] | null;
  /** So many lessons, or so many kanji, to a unit. */
  pace: 'lessons' | 'characters';
  size: number;
  opening: UnitOpening;
  /** With `at`: when the first opens, and the days they open on, 0 being Monday; none is a week apart. */
  first_at: string | null;
  weekdays: number[];
  time_zone: string;
  /** The exercises each unit gets; null is one the student chooses. */
  exercises: (string | null)[];
  /** Ask only words whose kanji are all taught by the end of the unit. */
  readable: boolean;
  /** What each unit's homework, and each test, is called before the unit's title; null for none. */
  homework?: string | null;
  test?: string | null;
  /** A test after so many units. */
  test_every?: number;
  limit?: number | null;
};

export type PlannedUnit = { title: string; characters: string[]; opens_at: string | null };

/** The units a plan would make, for a class that need not exist yet. */
export function previewPlan(plan: PlanRequest, language: string, signal?: AbortSignal): Promise<{ units: PlannedUnit[] }> {
  return apiRequest(`/class-plans/preview?language=${encodeURIComponent(language)}`, { method: 'POST', body: plan, signal });
}

/** Every change answers with the whole curriculum as it is now. */
function changePlan(classroomId: string, path: string, method: 'POST' | 'PUT' | 'DELETE', body?: unknown): Promise<Curriculum> {
  return apiRequest<Curriculum>(`/classrooms/${encodeURIComponent(classroomId)}${path}`, { method, body });
}
const changeUnits = (classroomId: string, path: string, method: 'POST' | 'PUT' | 'DELETE', body?: unknown) =>
  changePlan(classroomId, `/units${path}`, method, body);
const unitPath = (unitId: string) => `/${encodeURIComponent(unitId)}`;

export const addUnit = (classroomId: string, unit: UnitInput) => changeUnits(classroomId, '', 'POST', unit);

export const updateUnit = (classroomId: string, unitId: string, unit: UnitInput) =>
  changeUnits(classroomId, unitPath(unitId), 'PUT', unit);

/** `work`: what becomes of its homework and tests; needed when it has any. */
export const deleteUnit = (classroomId: string, unitId: string, work?: 'keep' | 'delete') =>
  changeUnits(classroomId, `${unitPath(unitId)}${work ? `?work=${work}` : ''}`, 'DELETE');

export const reorderUnits = (classroomId: string, unitIds: string[]) =>
  changeUnits(classroomId, '/order', 'PUT', { unit_ids: unitIds });

export const openAllUnits = (classroomId: string) => changeUnits(classroomId, '/open', 'POST');

/** Move this unit and the later ones that are still closed, with their homework's and tests' dates. */
export const moveUnits = (classroomId: string, unitId: string, days: number, timeZone: string) =>
  changeUnits(classroomId, `${unitPath(unitId)}/move`, 'POST', { days, time_zone: timeZone });

export const buildUnits = (classroomId: string, plan: PlanRequest) =>
  changeUnits(classroomId, '/build', 'POST', plan);

const stepPath = (stepId: string) => `/steps/${encodeURIComponent(stepId)}`;

export const addStep = (classroomId: string, unitId: string, step: StepInput) =>
  changeUnits(classroomId, `${unitPath(unitId)}/steps`, 'POST', step);

export const changeStep = (classroomId: string, stepId: string, step: StepInput) =>
  changePlan(classroomId, stepPath(stepId), 'PUT', step);

/** Into a unit, before so many of its other steps. */
export const placeStep = (classroomId: string, stepId: string, unitId: string, position: number) =>
  changePlan(classroomId, `${stepPath(stepId)}/place`, 'PUT', { unit_id: unitId, position });

export const duplicateStep = (classroomId: string, stepId: string) =>
  changePlan(classroomId, `${stepPath(stepId)}/copy`, 'POST');

/** `work`: what becomes of the homework or the test; needed for those. */
export const deleteStep = (classroomId: string, stepId: string, work?: 'keep' | 'delete') =>
  changePlan(classroomId, `${stepPath(stepId)}${work ? `?work=${work}` : ''}`, 'DELETE');

// --- tests -----------------------------------------------------------------
export type QuestionDraft = {
  answer_type: 'choice' | 'text';
  prompt: string;
  prompt_note: string;
  expected_text: string | null;
  /** Also accept the model answer in kana; `kana_answer` empty lets the server work it out. */
  accept_kana: boolean;
  kana_answer: string | null;
  accepted_answers: AcceptedAnswer[];
  points: number;
  /** `note`: why the option is wrong, shown to students once they hand in ('' for none). */
  options: { text: string; is_correct: boolean; note: string }[];
};

export type AnswerPreviewInput = {
  expected_text: string;
  accept_kana: boolean;
  kana_answer: string | null;
  accepted_answers: AcceptedAnswer[];
  /** An answer to try; omitted, nothing is graded. */
  sample?: string;
};

export type AnswerPreview = {
  has_kanji: boolean;
  /** Null when some kanji's reading is unknown (listed in `unknown`). */
  kana_form: string | null;
  /** Kanji outside any known word, whose reading was guessed. */
  guessed: { character: string; reading: string }[];
  unknown: string[];
  /** `index` counts the accepted answers from 0. */
  pattern_problems: { index: number; message: string }[];
  sample: {
    credit: number;
    matched_by: 'model' | 'kana' | 'accepted' | 'pattern';
    matched_index: number | null;
    compared_with: string;
  } | null;
};

/**
 * What a typed question being written accepts, and how an answer would score.
 * Graded by the server's own code, so it is exactly what a student would get.
 */
export function previewAnswer(input: AnswerPreviewInput, signal?: AbortSignal): Promise<AnswerPreview> {
  return apiRequest<AnswerPreview>('/tests/answer-preview', { method: 'POST', body: input, signal });
}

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
  /** ISO timestamp after which nobody can start it, or null for never. */
  due_at: string | null;
  /** How many times a student may hand it in; null for no limit. */
  max_attempts: number | null;
  /** When students may read their papers back. */
  results_shown: ResultsShown;
  parts: PartInput[];
};

/** Questions an exercise would ask of a deck, to keep, change or draw again. Nothing is saved. */
export function drawQuestions(deckId: string, settings: StepSettings): Promise<{ questions: QuestionDraft[] }> {
  return apiRequest('/tests/draw', { method: 'POST', body: { deck_id: deckId, settings } });
}

/** `unitId`: the unit of one of its classes it goes into. */
export function createTest(input: TestDraft, unitId?: string): Promise<Test> {
  return apiRequest<Test>('/tests', { method: 'POST', body: { ...input, unit_id: unitId ?? null } });
}

export function updateTest(id: string, input: Partial<TestDraft>): Promise<Test> {
  return apiRequest<Test>(`/tests/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    // `available_from: null` is ambiguous over the wire — "leave it" or "clear
    // it" — so the intent is sent explicitly rather than inferred.
    body: {
      ...input,
      clear_available_from: 'available_from' in input && input.available_from === null,
      clear_due_at: 'due_at' in input && input.due_at === null,
      clear_max_attempts: 'max_attempts' in input && input.max_attempts === null,
    },
  });
}

/** Every time one student sat this test, newest first. */
export function listTestAttempts(testId: string, studentId: string): Promise<AttemptRecord[]> {
  return apiRequest<AttemptRecord[]>(
    `/tests/${encodeURIComponent(testId)}/attempts?student_id=${encodeURIComponent(studentId)}`,
  );
}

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

/** Your own attempts at a test sat directly, newest first, each with its paper. */
export function fetchMyTestResults(testId: string, signal?: AbortSignal): Promise<MyResults> {
  return apiRequest<MyResults>(`/tests/${encodeURIComponent(testId)}/my-results`, { signal });
}

const ofPart = (partId?: string) => (partId ? `?part_id=${encodeURIComponent(partId)}` : '');

/** Your own attempts at a part of homework, newest first, with the papers of questions and tests. */
export function fetchMyAssignmentResults(assignmentId: string, partId?: string, signal?: AbortSignal): Promise<MyResults> {
  return apiRequest<MyResults>(`/assignments/${encodeURIComponent(assignmentId)}/my-results${ofPart(partId)}`, {
    signal,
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
  return classroomId ? fetchAll() : (await cached(HOMEWORK_KEY, fetchAll)).map(upgradedHomework);
}

export type AssignmentDraft = {
  title: string;
  instructions: string;
  /** At least one class. */
  classroom_ids: string[];
  parts: PartInput[];
  pass_rule: PassRule;
  in_order: boolean;
  due_at?: string | null;
  min_pass_rate: number;
};

/** `unitId`: the unit of one of its classes it goes into. */
export function createAssignment(input: AssignmentDraft, unitId?: string): Promise<Assignment> {
  return apiRequest<Assignment>('/assignments', { method: 'POST', body: { ...input, unit_id: unitId ?? null } });
}

export function fetchAssignment(id: string, signal?: AbortSignal): Promise<Assignment> {
  return apiRequest<Assignment>(`/assignments/${encodeURIComponent(id)}`, { signal });
}

export function updateAssignment(id: string, input: AssignmentDraft): Promise<Assignment> {
  return apiRequest<Assignment>(`/assignments/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: { ...input, clear_due_at: !input.due_at },
  });
}

/** Every attempt one student made at this homework, newest first. */
export function listAssignmentAttempts(
  assignmentId: string,
  studentId: string,
): Promise<AttemptRecord[]> {
  return apiRequest<AttemptRecord[]>(
    `/assignments/${encodeURIComponent(assignmentId)}/attempts?student_id=${encodeURIComponent(studentId)}`,
  );
}

export function deleteAssignment(id: string): Promise<void> {
  return apiRequest<void>(`/assignments/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

/** Starts an attempt at a part of homework and returns the quiz session to sit. */
export function startAttempt(assignmentId: string, partId?: string): Promise<QuizSession> {
  return apiRequest<QuizSession>(
    `/assignments/${encodeURIComponent(assignmentId)}/attempts${ofPart(partId)}`,
    { method: 'POST' },
  );
}
