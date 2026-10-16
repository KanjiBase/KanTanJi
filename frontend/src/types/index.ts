/** Mirrors the pydantic schemas in backend/app/schemas. */

export type RubySegment = {
  text: string;
  ruby: string | null;
};

export type DeckMeta = {
  id: string;
  title: string;
  kanji_count: number;
  vocab_count: number;
  /** True for decks the learner assembled themselves. */
  is_custom: boolean;
  /** For custom decks, the deck their selections point into. */
  source_deck_id: string | null;
};

export type VocabItem = {
  id: string;
  deck_id: string;
  kanji: string;
  tango_raw: string;
  surface: string;
  reading: string;
  segments: RubySegment[];
  imi: string;
};

export type KanjiEntry = {
  kanji: string;
  kunyomi: string[];
  onyomi: string[];
  vocab: VocabItem[];
};

export type DeckDetail = DeckMeta & {
  entries: KanjiEntry[];
};

/** A saved custom deck, together with the selections that produced it. */
export type CustomDeck = {
  deck: DeckMeta;
  kanji: string[];
  vocab_ids: string[];
};

export type UserRole = 'student' | 'teacher' | 'admin';

export type User = {
  id: string;
  username: string;
  display_name: string;
  role: UserRole;
  created_at: string;
};

export function canTeach(user: User | null): boolean {
  return user?.role === 'teacher' || user?.role === 'admin';
}

export type TokenResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
};

/** `choice` = pick an option, `text` = type the answer. */
export type AnswerType = 'choice' | 'text';

export type QuizMode = {
  key: string;
  label: string;
  description: string;
  answer_type: AnswerType;
};

export type QuestionPrompt = {
  vocab_id: string;
  kanji: string;
  surface: string;
  /** Empty for reading exercises — the client must not know the answer. */
  reading: string;
  segments: RubySegment[];
};

export type QuizOption = {
  id: string;
  text: string;
};

export type QuizQuestion = {
  id: string;
  index: number;
  answer_type: AnswerType;
  /** What this question is worth. 1 for generated exercises. */
  points: number;
  prompt: QuestionPrompt;
  options: QuizOption[];
};

export type SessionProgress = {
  answered: number;
  /** Questions answered with full credit. */
  correct: number;
  /** Sum of all scores; half points make this fractional. */
  score: number;
  /** Points available. Equals `total` unless a teacher weighted the questions. */
  max_score: number;
  total: number;
  finished: boolean;
};

export type QuizSession = {
  id: string;
  deck_id: string;
  deck_title: string;
  mode: string;
  answer_type: AnswerType;
  /** Set when this session is an attempt at a piece of homework. */
  assignment_id: string | null;
  questions: QuizQuestion[];
  progress: SessionProgress;
};

/** One aligned character between what was typed and what was expected. */
export type DiffCell = {
  status: 'match' | 'substitution' | 'missing' | 'extra';
  expected: string | null;
  actual: string | null;
};

export type AnswerResult = {
  question_id: string;
  answer_type: AnswerType;
  /** Credit earned, scaled by what the question was worth. */
  score: number;
  /** What the question was worth. 1 for generated exercises. */
  points: number;
  is_correct: boolean;

  selected_option_id: string | null;
  correct_option_id: string | null;

  submitted_text: string | null;
  expected_text: string | null;
  diff: DiffCell[];

  progress: SessionProgress;
  bamboo_awarded: number;
  bamboo_balance: number | null;
  /** Present on the final answer of a homework attempt: what was filed. */
  submission: SubmissionSummary | null;
};

// --- classrooms, tests and homework ----------------------------------------

export type ClassroomMember = {
  student_id: string;
  username: string;
  display_name: string;
  joined_at: string;
};

export type Classroom = {
  id: string;
  name: string;
  description: string;
  teacher_id: string;
  teacher_name: string;
  /** Only ever sent to the teacher who owns the class. */
  join_code: string | null;
  archived: boolean;
  member_count: number;
  assignment_count: number;
  created_at: string;
};

export type ClassroomDetail = Classroom & {
  members: ClassroomMember[];
  deck_ids: string[];
};

export type TestOption = {
  id: string;
  text: string;
  /** Null for students — the answer key is withheld. */
  is_correct: boolean | null;
};

export type TestQuestion = {
  id: string;
  position: number;
  answer_type: AnswerType;
  prompt: string;
  prompt_note: string;
  points: number;
  options: TestOption[];
  expected_text: string | null;
};

export type Test = {
  id: string;
  title: string;
  description: string;
  teacher_id: string;
  /** Every class this test is set for. Empty means it is a template. */
  classroom_ids: string[];
  classroom_names: string[];
  question_count: number;
  total_points: number;
  questions: TestQuestion[];
  /** ISO timestamp, or null for "open as soon as it is set". */
  available_from: string | null;
  created_at: string;
};

/** A test as a student sees it: no answer key, plus their standing. */
export type TestForStudent = Test & {
  /** False while the test exists but has not opened yet. */
  is_open: boolean;
  best_score: number | null;
  attempts: number;
};

/** A test with no classes is kept only to copy from. */
export function isTemplate(test: Test): boolean {
  return test.classroom_ids.length === 0;
}

export type AssignmentKind = 'deck_practice' | 'test';

export type SubmissionSummary = {
  student_id: string;
  display_name: string;
  attempts: number;
  best_score: number;
  max_score: number;
  best_pass_rate: number;
  passed: boolean;
  last_submitted_at: string | null;
  late: boolean;
};

export type Assignment = {
  id: string;
  classroom_id: string;
  classroom_name: string;
  title: string;
  instructions: string;
  kind: AssignmentKind;
  deck_id: string | null;
  deck_title: string | null;
  mode: string | null;
  question_count: number | null;
  test_id: string | null;
  test_title: string | null;
  due_at: string | null;
  min_pass_rate: number;
  created_at: string;
  /** Present for a student looking at their own homework. */
  my_submission: SubmissionSummary | null;
  /** Present for the teacher: how the class is doing. */
  submissions: SubmissionSummary[] | null;
  class_size: number | null;
  passed_count: number | null;
};

// --- text analyser ---------------------------------------------------------

/**
 * `word` = matched a word in the library, `kanji` = single-character fallback,
 * `text` = kana or punctuation passed through untouched.
 */
export type TokenKind = 'word' | 'kanji' | 'text';

export type ReadingCandidate = {
  reading: string;
  imi: string | null;
  vocab_id: string | null;
  deck_id: string | null;
};

export type AnalyzedToken = {
  kind: TokenKind;
  surface: string;
  reading: string | null;
  segments: RubySegment[];
  candidates: ReadingCandidate[];
  imi: string | null;
  known: boolean;
};

export type KanjiSummary = {
  character: string;
  kunyomi: string[];
  onyomi: string[];
  known: boolean;
  occurrences: number;
};

export type AnalyzeResult = {
  tokens: AnalyzedToken[];
  kanji: KanjiSummary[];
  total_kanji: number;
  distinct_kanji: number;
  unknown_kanji: number;
  matched_words: number;
};

// --- garden ----------------------------------------------------------------

export type Plant = {
  id: string;
  name: string;
  name_ja: string;
  emoji: string;
  cost: number;
  category: string;
  description: string;
};

/** The surface the scene is laid out on. */
export type Ground = 'dirt' | 'grass' | 'moss' | 'sand';

/** How the garden is doing. Derived server-side from practice history. */
export type CareStage = 'thriving' | 'recovering' | 'wilting' | 'wilted';

export type GardenItem = {
  id: number;
  plant_id: string;
  /** Fractions of the scene, 0–1 — not pixels, so a layout survives any screen. */
  x: number;
  y: number;
  scale: number;
  /** Paint order. Higher is nearer the viewer. */
  z: number;
  planted_at: string;
};

export type GardenCare = {
  stage: CareStage;
  /** 0 (neglected) to 1 (thriving). Drives how drained the colours are. */
  health: number;
  idle_hours: number;
  /** Finished sessions still needed to bring the garden back. 0 when well. */
  sessions_to_recover: number;
  last_practised_at: string | null;
};

export type GardenState = {
  bamboo: number;
  ground: Ground;
  items: GardenItem[];
  care: GardenCare;
  grounds: Ground[];
};
