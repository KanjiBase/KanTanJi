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

export type User = {
  id: string;
  username: string;
  display_name: string;
  created_at: string;
};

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
  prompt: QuestionPrompt;
  options: QuizOption[];
};

export type SessionProgress = {
  answered: number;
  /** Questions answered with full credit. */
  correct: number;
  /** Sum of all scores; half points make this fractional. */
  score: number;
  total: number;
  finished: boolean;
};

export type QuizSession = {
  id: string;
  deck_id: string;
  deck_title: string;
  mode: string;
  answer_type: AnswerType;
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
  /** 1 for correct, 0.5 when a typed reading is one character off, else 0. */
  score: number;
  is_correct: boolean;

  selected_option_id: string | null;
  correct_option_id: string | null;

  submitted_text: string | null;
  expected_text: string | null;
  diff: DiffCell[];

  progress: SessionProgress;
  bamboo_awarded: number;
  bamboo_balance: number | null;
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

export type GardenTile = {
  x: number;
  y: number;
  plant_id: string;
  planted_at: string;
};

export type GardenState = {
  size: number;
  bamboo: number;
  tiles: GardenTile[];
};
