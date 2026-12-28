/** Mirrors the pydantic schemas in backend/app/schemas. */

export type RubySegment = {
  text: string;
  ruby: string | null;
};

export type DeckKind = 'library' | 'personal' | 'custom';

export type DeckMeta = {
  id: string;
  title: string;
  kanji_count: number;
  vocab_count: number;
  /** True for anything that is not a shared library deck. */
  is_custom: boolean;
  kind: DeckKind;
  /** True when you own it. A deck shared with your class is visible, not yours. */
  is_owner: boolean;
  /**
   * Whether the deck builder may open it. Ask this rather than re-deriving it
   * from `kind` and `is_owner` — that re-derivation is what once put an Edit
   * button on a classmate's shared deck.
   */
  can_edit: boolean;
  /** Owns its own kanji and words, so a custom deck can be built from it. */
  can_be_source: boolean;
  /** For custom decks, the decks their selections point into, in order. */
  source_deck_ids?: string[];
  /** The first of `source_deck_ids` (older servers send only this). */
  source_deck_id: string | null;
  /** How many lessons it has: a course's, or a personal deck's own (0 otherwise). */
  lesson_count?: number;
  /** The KanjiBase release the course was last synced from. */
  release?: string | null;
  /** Courses: the name per language, where it has one; `title` is the primary's. */
  titles?: Record<string, string>;
  /** Courses: every KanjiBase language, in order, and how complete the course is in it. */
  coverage?: LanguageCoverage[];
};

/** How much of a course has a meaning in one language, in percent. */
export type LanguageCoverage = { language: string; percent: number };

/** A KanjiBase note on a word or kanji, in one language. */
export type WordNote = { label: string; text: string; format?: string; significance?: number };

/** What is shown about a word once it is answered, in the session's language. */
export type AboutWord = {
  notes: { label: string; text: string }[];
  examples: { segments: RubySegment[]; translation: string }[];
};

export type WordExample = {
  /** Furigana markup, like `tango_raw`. */
  text: string;
  segments: RubySegment[];
  /** Per language that has one. */
  translations: Record<string, string>;
};

export type VocabItem = {
  id: string;
  deck_id: string;
  /** The kanji it is filed under; empty for a word written without kanji. */
  kanji: string;
  tango_raw: string;
  surface: string;
  reading: string;
  segments: RubySegment[];
  /** Meaning in the library's primary language; empty where a library word has none. */
  imi: string;
  /** Meaning per language, from KanjiBase. Missing for decks from JSON files. */
  meanings?: Record<string, string>;
  labels?: string[];
  /** Stored in a library deck: its meanings are strict per language (`meaningOf`). */
  library?: boolean;
  /** KanjiBase's notes, per language that has them. */
  notes?: Record<string, WordNote[]>;
  /** KanjiBase's example sentences, each with its translations. */
  examples?: WordExample[];
  /** Its furigana was split over the kanji by a guess at import, for the learner to confirm. */
  furigana_auto?: boolean;
  /** The KanjiBase word this one is, for a link to it there. Missing for a word not from KanjiBase. */
  kb_entity_id?: string | null;
  /** The word's own lesson key, where it is not its kanji's: a personal deck's words without kanji. */
  lesson?: string | null;
  /**
   * Importance in its course: 0 = every kanji in it is already taught,
   * 1 = one comes later in the lesson, 2 = in a later lesson or not in the course.
   */
  level?: number;
};

export type KanjiEntry = {
  /** The kanji; empty for the kana section. */
  kanji: string;
  /**
   * The deck's kana section: its words written without kanji. At most one per
   * deck, always last, never counted as a kanji. Read it with `isKanaEntry`,
   * which also recognises copies saved before the flag existed.
   */
  kana?: boolean;
  kunyomi: string[];
  onyomi: string[];
  meanings?: Record<string, string>;
  /** KanjiBase's tags on the kanji itself (`jlpt:N5`, `wk:1`, free tags). */
  tags?: string[];
  notes?: Record<string, WordNote[]>;
  /** Key of the lesson that teaches it, in a deck with lessons. */
  lesson?: string | null;
  vocab: VocabItem[];
};

/** A section of a deck: a course's, or one a personal deck was arranged into. */
export type Lesson = {
  key: string;
  name: string;
  /** A course's lesson: its name per language, where it has one. */
  names?: Record<string, string>;
  kanji: string[];
};

export type DeckDetail = DeckMeta & {
  entries: KanjiEntry[];
  /** The course's lessons, in order. Empty or missing for decks without any. */
  lessons?: Lesson[];
  /** The languages of the courses its words come from, the primary one first; empty when it has none. */
  languages?: string[];
};

/** A saved custom deck, together with the selections that produced it. */
/** What a custom deck takes from one source deck. */
export type SourcePick = {
  deck_id: string;
  /** Whole sections, by kanji; `''` is the kana section. */
  kanji: string[];
  vocab_ids: string[];
};

/** One of a custom deck's own lessons, with what the deck builder put in it. */
export type CustomLesson = {
  /** Its key; one the builder made up for a new lesson until it is saved. */
  key: string;
  name: string;
  /** Its kanji, by character. */
  kanji: string[];
  /** Its words without kanji, by id. */
  vocab_ids: string[];
};

export type CustomDeck = {
  deck: DeckMeta;
  /** Per source, in order. Missing from older servers, which send only the two lists below. */
  sources?: SourcePick[];
  kanji: string[];
  vocab_ids: string[];
  /** The deck's own lessons, in order. Missing from older servers. */
  lessons?: CustomLesson[];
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
  /**
   * Meaning → word: the meaning asked about. Then the word is the answer, so
   * `kanji`, `surface`, `reading` and `segments` are empty.
   */
  meaning?: string | null;
};

export type QuizOption = {
  id: string;
  text: string;
  /** An option that is a Japanese word: its furigana, shown after answering. */
  segments?: RubySegment[] | null;
};

export type QuizQuestion = {
  id: string;
  index: number;
  /** The exercise it belongs to, when a session has several: else the session's. */
  mode?: string;
  answer_type: AnswerType;
  /** What this question is worth. 1 for generated exercises. */
  points: number;
  prompt: QuestionPrompt;
  options: QuizOption[];
  /**
   * Typed questions: `kana` turns romaji into kana as you type (the default),
   * `text` is a plain box, for a teacher's answer in Latin letters.
   */
  typed_input?: 'kana' | 'text';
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

export type PaperSection = {
  title: string;
  /** Position of its first question. */
  start: number;
  materials: Step[];
};

export type QuizSession = {
  id: string;
  deck_id: string;
  deck_title: string;
  mode: string;
  answer_type: AnswerType;
  /** Set when this session is an attempt at a piece of homework. */
  assignment_id: string | null;
  /** The part of it. */
  part_id?: string | null;
  /** Of a paper: its questions in groups, each with what is read or looked at with them. */
  sections?: PaperSection[];
  questions: QuizQuestion[];
  progress: SessionProgress;
};

/** One aligned character between what was typed and what was expected. */
export type DiffCell = {
  status: 'match' | 'substitution' | 'missing' | 'extra';
  expected: string | null;
  actual: string | null;
};

/** How one question of a submitted test was marked. */
export type QuestionResult = {
  question_id: string;
  answer_type: AnswerType;
  score: number;
  points: number;
  is_correct: boolean;
  selected_option_id: string | null;
  /** Revealed only after the paper is handed in. */
  correct_option_id: string | null;
  submitted_text: string | null;
  expected_text: string | null;
  diff: DiffCell[];
};

export type TestResult = {
  results: QuestionResult[];
  progress: SessionProgress;
  bamboo_awarded: number;
  bamboo_balance: number | null;
  submission: SubmissionSummary | null;
  /** The paper as it was sat and marked, for the results list. */
  review: ReviewQuestion[];
  /**
   * Whether the paper may be read yet. While it may not, `results` and
   * `review` come back empty and only the score is given.
   */
  release?: ResultsRelease | null;
};

/**
 * When a student may read a handed-in test back: once it closes (needs a
 * deadline), once every attempt is used (needs a limit), or straight away.
 */
export type ResultsShown = 'on_close' | 'after_last_attempt' | 'after_submit';

/** Whether one student may read their papers at one test, in one place. */
export type ResultsRelease = {
  rule: ResultsShown;
  shown: boolean;
  /** on_close: when the answers come out (the closing time plus the hand-in time). */
  shown_at: string | null;
  /** null: no limit. */
  max_attempts: number | null;
  attempts_used: number;
};

/** One option of a handed-in question. Mirrors backend ReviewOption. */
export type ReviewOption = {
  id: string;
  text: string;
  is_correct: boolean;
  /** The teacher's note on why it is wrong; '' when there is none. */
  note: string;
};

/**
 * One question of a handed-in test, as it was sat and marked. Kept with the
 * attempt as a copy, so editing the test later changes none of it.
 */
export type ReviewQuestion = {
  position: number;
  answer_type: AnswerType;
  prompt: string;
  prompt_note: string;
  points: number;
  score: number;
  is_correct: boolean;
  /** In the order the student saw them. */
  options: ReviewOption[];
  picked_option_id: string | null;
  /** What was typed ('' for nothing); null for a choice question. */
  typed: string | null;
  /** The accepted answer the typed one was compared with. */
  expected_text: string | null;
  /** The teacher's model answer, when another accepted form was compared with. */
  model_answer: string | null;
  diff: DiffCell[];
  /** Kinds of mistake, the same the statistics count. */
  mistakes: MistakeKind[];
};

/** One attempt with its paper; `questions` is empty for one made before papers were kept. */
export type AttemptReview = {
  id: string;
  submitted_at: string;
  score: number;
  max_score: number;
  questions: ReviewQuestion[];
};

/** Your own attempts at one test (sat directly or as homework), newest first. */
export type MyResults = {
  title: string;
  /** While `release.shown` is false, each attempt has its score but no questions. */
  attempts: AttemptReview[];
  release?: ResultsRelease | null;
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
  /** Meaning prompts: the word asked for, revealed once answered. */
  answer_word?: { surface: string; reading: string; segments: RubySegment[] } | null;
  /**
   * Word → reading, for a word written the same as another entry of the deck
   * (十分: じゅっぷん, じゅうぶん): every reading with its meaning, the one
   * `expected_text` is a form of first. Any of them was right.
   */
  readings?: { reading: string; meaning: string }[] | null;
  /** Device practice only: the word's notes and examples. Never part of a question. */
  about?: AboutWord | null;
  /** Device practice only: what was asked (`exercises/items.ts`), to star it. */
  item?: string;
  /**
   * The KanjiBase word asked about, revealed once answered, for a link to it
   * there. Set by practice on the device; missing for a word not from
   * KanjiBase and for a teacher's test.
   */
  kb_entity_id?: string | null;

  progress: SessionProgress;
  /** Practice: negative for a mistake, which costs bamboo. */
  bamboo_awarded: number;
  bamboo_balance: number | null;
  /** Practice: right answers in a row after this one. */
  combo?: number;
  /** Practice: what this answer was paid at (1 for a mistake). */
  multiplier?: number;
  /** Practice: this answer ended a combo that had reached a tier. */
  combo_broken?: boolean;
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

/** A deck of a class's curriculum, and the lessons of it that are open. */
export type ClassStudy = {
  deck_id: string;
  title: string;
  titles?: Record<string, string>;
  /** Null, with no characters either: the whole deck. May name a lesson the deck no longer has. */
  lesson_keys: string[] | null;
  /** Kanji it covers besides those lessons. */
  characters?: string[] | null;
  /** False for a course that has left the catalogue. */
  available: boolean;
  /** Of units before the one the learner starts at in a public class: known, so only brought back. */
  before_start?: boolean;
};

/** The deck whose order of kanji a class follows. */
export type Ordering = { deck_id: string; title: string; titles?: Record<string, string> };

export type Classroom = {
  id: string;
  name: string;
  description: string;
  teacher_id: string;
  teacher_name: string;
  /** Only ever sent to the teacher who owns the class. */
  join_code: string | null;
  archived: boolean;
  /** What its new homework is in (null = the language of the homework's course). */
  meaning_language?: string | null;
  ordering?: Ordering | null;
  /** The part of it the class goes through; null is from its first, to its last. */
  first_character?: string | null;
  last_character?: string | null;
  member_count: number;
  assignment_count: number;
  /** What it studies: the lessons of every unit open by now. */
  studies: ClassStudy[];
  /** Where it is, which Practise opens on. Missing from a copy kept by an older version. */
  current?: ClassStudy[];
  /** The unit it is at, when the next one opens, and how many there are. */
  unit_title?: string | null;
  next_opening_at?: string | null;
  unit_count?: number;
  /** The decks shared with it. */
  deck_ids: string[];
  /** Made from a course for anyone to join, gone through at one's own pace; who is in it is told to nobody. */
  public?: boolean;
  /** In a public class: the unit this learner starts at (null: its first). */
  start_unit_id?: string | null;
  created_at: string;
};

/** A public class as it is offered to anyone. */
export type PublicClass = {
  id: string;
  name: string;
  ordering: Ordering | null;
  unit_count: number;
  member_count: number;
  /** Whether you are in it. */
  joined: boolean;
};

export type UnitOpening = 'now' | 'at' | 'later';

/** Which words of a deck: everything given has to hold, and what is missing limits nothing. */
export type WordSelection = {
  lesson_keys?: string[] | null;
  /** The words listed under these kanji. */
  characters?: string[] | null;
  /** Only words that can be read once the deck is learnt up to this kanji. */
  readable_to?: string | null;
  word_ids?: string[] | null;
  max_level?: number | null;
  labels?: string[] | null;
};

/** What was chosen in a step; which of these it has is up to its kind (`src/steps`). */
export type StepSettings = WordSelection & {
  /** The exercise; missing: whichever the student likes. */
  mode?: string | null;
  options?: Record<string, boolean>;
  question_count?: number | null;
  text?: string;
  url?: string | null;
  /** Students say themselves when they are done with it. */
  mark?: boolean;
  /** An exercise in homework: the languages the teacher allows meanings in (missing: any the deck has). */
  meaning_languages?: string[] | null;
  /** Questions in homework: how often they may be handed in, and when their answers show. */
  max_attempts?: number | null;
  results_shown?: ResultsShown;
  /** What questions were drawn from, to draw them again. Only their teacher has it. */
  drawn_from?: DrawnFrom;
};

/** An exercise to draw questions with. */
export type DrawnFrom = Omit<StepSettings, 'drawn_from'> & { deck_id?: string | null };

/** A file of a class, as a step shows it. */
export type FileOfStep = { id: string; name: string; mime: string; size: number };

export type ClassFile = FileOfStep & {
  created_at: string;
  /** Students have it whatever is open in the plan. */
  always_available: boolean;
  /** Titles of the units it is in; a student's: of those open to them. */
  units: string[];
};

export type ClassFiles = {
  files: ClassFile[];
  /** A teacher's, in bytes: what all their files take, and may take. */
  used: number | null;
  quota: number | null;
  max_size: number | null;
};

/** What has to be done before a unit or a step opens to a student. */
export type Condition = {
  unit_id: string | null;
  step_id: string | null;
  /** Handing it in is enough, passed or not. */
  handed_in: boolean;
  /** What is waited for, and of a step its kind. */
  title: string;
  kind: string | null;
  /** A student's: whether they have done it. */
  met: boolean | null;
};

/** What waiting looks like, for a unit and for a step. Missing from a copy an older version kept. */
type Waiting = {
  after?: Condition[];
  /** A teacher's: how many students the conditions hold back. */
  held_count?: number | null;
};

/** One thing to do or look at in a unit. */
export type Step = Waiting & {
  id: string;
  /** A kind of `src/steps`, or one newer than this app. */
  kind: string;
  /** The homework's or the test's; else its own, possibly empty. */
  title: string;
  settings: StepSettings;
  /** False for a student while it waits; they get its title and why. */
  is_open: boolean;
  opens_at: string | null;
  deck_id: string | null;
  deck_title: string;
  deck_titles?: Record<string, string>;
  /** False for a course that has left the catalogue. */
  available: boolean;
  /** Missing from a copy an older version kept. */
  file?: FileOfStep | null;
  assignment_id: string | null;
  test_id: string | null;
  due_at: string | null;
  /** A student's: how much is done, of its words, or of 1 for homework and a test. */
  done?: number | null;
  /** Null where nothing can be done. */
  total?: number | null;
  /** A student's, of an exercise: the words still to get right. */
  left?: string[] | null;
  /** Of questions or a test in homework. */
  question_count?: number | null;
  /** A later unit waits for it: done, it opens the next part of the plan. */
  checkpoint?: boolean;
};

/** A step of homework or of a test. */
export type WorkPart = Step & {
  /** Its teacher's: its own questions. A student gets them on starting. */
  questions: TestQuestion[];
  total_points?: number | null;
  /** In homework, of questions or a test. */
  max_attempts?: number | null;
  results_shown?: ResultsShown | null;
  /** A student's: whether they may read their papers yet, and how far they are. */
  release?: ResultsRelease | null;
  result?: PartResult | null;
};

export type PartResult = {
  step_id: string;
  attempts: number;
  best_score: number;
  max_score: number;
  best_pass_rate: number;
  passed: boolean;
};

export type ClassUnit = Waiting & {
  id: string;
  title: string;
  opening: UnitOpening;
  /** Only with `at`. */
  opens_at: string | null;
  is_open: boolean;
  is_current: boolean;
  /** A student's: before the unit they start at, so known without doing it. */
  before_start?: boolean;
  /** A teacher's: students who have done all of it. Null while nothing in it can be done. */
  finished_count?: number | null;
  /** The kanji it is about; null when that was not said, or it has not opened. */
  characters?: string[] | null;
  /** Its steps. Empty for a student until the unit opens. */
  items: Step[];
};

export type Curriculum = {
  classroom_id: string;
  units: ClassUnit[];
  next_opening_at: string | null;
  /** A teacher's: the kanji of the class's range that no unit is about. */
  unplanned?: string[];
};

/** Whether the class is the user's to run. A teacher may also be a student in a colleague's. */
export function teachesClass(user: User | null, room: Classroom): boolean {
  return canTeach(user) && room.teacher_id === user?.id;
}

export type ClassroomDetail = Classroom & {
  /** Empty for anybody but the class's teacher. */
  members: ClassroomMember[];
};

export type TestOption = {
  id: string;
  text: string;
  /** Null for students — the answer key is withheld. */
  is_correct: boolean | null;
  /** Why this option is wrong ('' for no note). Null for students, like the key. */
  note?: string | null;
};

export type TestQuestion = {
  id: string;
  position: number;
  answer_type: AnswerType;
  prompt: string;
  prompt_note: string;
  points: number;
  options: TestOption[];
  /** The model answer. Like the two below, null / empty for students. */
  expected_text: string | null;
  /** The model answer in kana, also accepted. Null when not asked for. */
  kana_answer: string | null;
  accepted_answers: AcceptedAnswer[];
};

/** One more answer a typed test question accepts. */
export type AcceptedAnswer = {
  text: string;
  /** A regular expression matched against the whole answer. */
  is_pattern: boolean;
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
  /** What it is made of; empty for a student, who gets it on starting. */
  parts: WorkPart[];
  /** ISO timestamp, or null for "open as soon as it is set". */
  available_from: string | null;
  /** After this nobody can start it; null means it never closes. */
  due_at?: string | null;
  /** How many times a student may hand it in; null for no limit. */
  max_attempts?: number | null;
  /** When students may read their papers back. */
  results_shown?: ResultsShown;
  created_at: string;
};

/** One student's standing on one test, as the teacher sees it. */
export type TestResultSummary = {
  student_id: string;
  display_name: string;
  attempts: number;
  best_score: number;
  max_score: number;
  last_submitted_at: string | null;
};

/** A test as its author sees it, with how the classes are doing. */
export type TestForTeacher = Test & {
  results: TestResultSummary[];
  /** Students across every class this test is set for. */
  class_size: number;
  /** How many of them have handed it in at least once. */
  sat_count: number;
};

/** A test as a student sees it: no answer key, plus their standing. */
export type TestForStudent = Test & {
  /** False while the test exists but has not opened yet. */
  is_open: boolean;
  /** True once its deadline passed (as the server saw it when the list was fetched). */
  is_closed?: boolean;
  best_score: number | null;
  attempts: number;
  /** When this student may read their papers back. */
  release?: ResultsRelease | null;
};

/** A test with no classes is kept only to copy from. */
export function isTemplate(test: Test): boolean {
  return test.classroom_ids.length === 0;
}

/** Homework of a class the user teaches; only then does it carry everybody's results. */
export function isOwnHomework(assignment: Assignment): boolean {
  return assignment.submissions !== null;
}

/**
 * The classes homework is set for, as parallel id and name lists.
 *
 * Homework used to belong to one class; a copy cached on the device before
 * that changed still carries `classroom_id`, and is read the same way.
 */
export function assignmentClasses(item: Assignment): { ids: string[]; names: string[] } {
  if (item.classroom_ids?.length) {
    return { ids: item.classroom_ids, names: item.classroom_names ?? [] };
  }
  return item.classroom_id
    ? { ids: [item.classroom_id], names: [item.classroom_name ?? ''] }
    : { ids: [], names: [] };
}

/** `each`: every part has to be passed; `total`: the average of the marks. */
export type PassRule = 'each' | 'total';

export type SubmissionSummary = {
  student_id: string;
  display_name: string;
  attempts: number;
  best_score: number;
  max_score: number;
  best_pass_rate: number;
  passed: boolean;
  /** Everything was tried at least once. Missing from a copy an older version kept. */
  handed_in?: boolean;
  /** Of the parts there is something to say about. */
  parts?: PartResult[];
  last_submitted_at: string | null;
  late: boolean;
  /** The latest attempt was done offline; its time comes from the device. */
  offline?: boolean;
};

/** One attempt by one student, in the teacher's attempt history. */
export type AttemptRecord = {
  submitted_at: string;
  score: number;
  max_score: number;
  /** Homework only: a test has no pass mark or lateness. */
  passed: boolean | null;
  late: boolean | null;
  offline: boolean;
  /** Homework only: the part it was at; null once that was removed. */
  step_id?: string | null;
};

export type Assignment = {
  id: string;
  /** Every class it is set for; a student is told only about their own. */
  classroom_ids: string[];
  classroom_names: string[];
  /** The single class of homework cached by an older version of the app. */
  classroom_id?: string;
  classroom_name?: string;
  title: string;
  instructions: string;
  /** What there is to do (`lib/homework.ts` gives a copy an older version kept its parts). */
  parts: WorkPart[];
  pass_rule: PassRule;
  /** A part opens once the one before it is done. */
  in_order: boolean;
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

/** How rarely an item drops from a chest, rarest last. Only the chest cares. */
export type Rarity = 'common' | 'rare' | 'epic' | 'legendary';

export const RARITIES: Rarity[] = ['common', 'rare', 'epic', 'legendary'];

export type Plant = {
  id: string;
  name: string;
  name_ja: string;
  emoji: string;
  cost: number;
  /** Missing from a catalogue cached before rarities existed: common. */
  rarity?: Rarity;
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
  /** Set when it was placed offline: the id the device gave it. */
  client_id?: string | null;
  /** Placed from the inventory: removing it puts it back there, not refunded. */
  from_inventory?: boolean;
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

/**
 * The garden's numbers, from the server, so the device can run the shop and
 * the care clock offline exactly the way the server will replay them.
 */
export type GardenRules = {
  bamboo_per_point: number;
  refund_ratio: number;
  max_items: number;
  min_scale: number;
  max_scale: number;
  idle_hours: number;
  recovery_sessions: number;
  /** The chest: each rarity's share of the drops. */
  drop_rates: Partial<Record<Rarity, number>>;
  /** Days in a row that earn a chest. */
  streak_days: number;
  /** A day counts with this many practices without a mistake… */
  streak_perfect: number;
  /** …or this many at `streak_half_ratio` or better. */
  streak_half_sessions: number;
  streak_half_ratio: number;
  /** Shorter practices do not count towards the streak. */
  streak_min_questions: number;
  /** Right answers in a row multiply what practice pays (`offline/payout.ts`)… */
  combo_tiers: ComboTier[];
  /** …and wrong ones cost bamboo, `miss_penalty_step` more each in a row, up to the max. */
  miss_penalty: number;
  miss_penalty_step: number;
  miss_penalty_max: number;
  /** A flash card pays this whatever its rating, for so many cards a day. */
  card_bamboo: number;
  cards_paid_per_day: number;
  /** All games together pay at most this a UTC day. Missing on an old copy. */
  game_bamboo_per_day?: number;
  /**
   * The chest each finished practice gives (`data/chests.json`, `for_practice`),
   * so the results can say so before the practice has synced. Null or missing:
   * none is given.
   */
  practice_chest?: PracticeChest | null;
};

/**
 * The chest given for practice: one for every practice of at least
 * `streak_min_questions` questions with at least `min_ratio` of the points.
 */
export type PracticeChest = {
  id: string;
  /** Name per language. */
  name: Record<string, string>;
  min_ratio: number;
  /** How many of each kind it drops: `items`, `cards`. */
  drops?: { items?: number; cards?: number };
};

/** From `at` right answers in a row, each pays `multiplier` × a point. */
export type ComboTier = { at: number; multiplier: number };

/** The practices on one local day that count towards the streak. */
export type StreakDay = {
  /** The learner's local date, YYYY-MM-DD. */
  day: string;
  perfect: number;
  qualifying: number;
  /** Flash cards rated. Missing on an old copy. */
  cards?: number;
  /** Bamboo games paid; such a row is for a UTC day. Missing on an old copy. */
  game_bamboo?: number;
};

export type GardenState = {
  bamboo: number;
  ground: Ground;
  items: GardenItem[];
  care: GardenCare;
  grounds: Ground[];
  /** Items owned but not in the scene, by plant id. Missing on an old copy. */
  inventory?: Record<string, number>;
  /** Chests earned and not opened yet. */
  chests?: number;
  /** Chests of other kinds given and not opened yet, by chest id. */
  owned_chests?: Record<string, number>;
  /** Recent days with streak practice, oldest first. */
  streak_days?: StreakDay[];
};

// --- statistics ------------------------------------------------------------
/** Mirrors backend/app/schemas/stats.py. */
export type KanjiStatus = 'weak' | 'learning' | 'strong' | 'few';
export type StudentFlag = 'inactive' | 'low' | 'dropping';
export type MistakeKind =
  | 'other_reading'
  | 'dakuten'
  | 'small_tsu'
  | 'long_vowel'
  | 'small_kana'
  | 'wrong_kana'
  | 'blank'
  | 'wrong'
  | 'shared_kanji'
  | 'same_reading'
  | 'other_choice';

export type StatsThresholds = {
  min_answers: number;
  weak: number;
  strong: number;
  revisit_share: number;
  min_student_answers: number;
  /** An example or a mix-up is listed from this many repeats on. */
  min_repeats: number;
  inactive_days: number;
  trend_days: number;
};

export type StatsTotals = {
  answers: number;
  accuracy: number | null;
  active_days: number;
  sessions: number;
  kanji: number;
  words: number;
  streak: number | null;
};

export type SeriesPoint = { start: string; answers: number; accuracy: number | null };
export type ModeStat = { mode: string; answers: number; accuracy: number | null };

export type KanjiStat = {
  kanji: string;
  answers: number;
  accuracy: number;
  blamed: number;
  status: KanjiStatus;
  last_at: string;
  mistakes: Record<string, number>;
  students: number;
  struggling: number;
  lesson: string | null;
};

export type WordStat = {
  key: string;
  /** What was asked (`exercises/items.ts`); missing from a copy saved by an older version. */
  item?: string | null;
  word: string;
  reading: string;
  meaning: string;
  kanji: string[];
  answers: number;
  accuracy: number;
  status: KanjiStatus;
  typical_wrong: string | null;
  typical_wrong_count: number;
  mistakes?: Partial<Record<MistakeKind, number>>;
};

export type MistakeExample = { word: string; expected: string; given: string; count: number };
export type MistakeStat = { kind: MistakeKind; count: number; students: number; examples: MistakeExample[] };
export type Confusion = {
  word: string;
  confused_with: string;
  count: number;
  kind: MistakeKind;
  students: number;
};

export type LessonStat = {
  key: string;
  name: string;
  /** Per language that has one, as in `Lesson`. */
  names?: Record<string, string>;
  position: number;
  kanji_count: number;
  practised: number;
  answers: number;
  accuracy: number | null;
  weak: number;
};

export type StudentRow = {
  student_id: string;
  display_name: string;
  username: string;
  joined_at: string;
  answers: number;
  accuracy: number | null;
  active_days: number;
  last_at: string | null;
  recent_accuracy: number | null;
  previous_accuracy: number | null;
  weak_kanji: number;
  flags: StudentFlag[];
};

export type StatsReport = {
  subject: {
    kind: 'me' | 'student' | 'classroom';
    id: string;
    name: string;
    joined_at: string | null;
    member_count: number | null;
  };
  scope: {
    days: number | null;
    since: string | null;
    deck_id: string | null;
    deck_title: string | null;
    deck_titles?: Record<string, string>;
    /** My progress for a class, and what the class studies (nothing yet = nothing is left out). */
    classroom_id?: string | null;
    studies?: ClassStudy[];
  };
  thresholds: StatsThresholds;
  totals: StatsTotals;
  /** Flash cards, in no accuracy; how they were marked is in your own report only. */
  cards?: { seen: number; again: number | null; hard: number | null; good: number | null };
  /** Answers given in games, by game; in no accuracy unless the report is about games. */
  games?: { app: string; answers: number }[];
  bucket: 'day' | 'week';
  series: SeriesPoint[];
  modes: ModeStat[];
  kanji: KanjiStat[];
  words: WordStat[];
  mistakes: MistakeStat[];
  confusions: Confusion[];
  lessons: LessonStat[];
  students: StudentRow[] | null;
  revisit: string[] | null;
};

export type QuestionStat = {
  question_id: string;
  position: number;
  prompt: string;
  answer_type: 'choice' | 'text';
  points: number;
  answer: string;
  answers: number;
  average: number | null;
  full_rate: number | null;
  wrong_answers: { given: string; count: number }[];
  kanji: string[];
};

export type TestStats = {
  test_id: string;
  title: string;
  submissions: number;
  students: number;
  questions: QuestionStat[];
};
