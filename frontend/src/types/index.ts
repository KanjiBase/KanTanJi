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

export type QuizMode = {
  key: string;
  label: string;
  description: string;
};

export type QuestionPrompt = {
  vocab_id: string;
  kanji: string;
  surface: string;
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
  prompt: QuestionPrompt;
  options: QuizOption[];
};

export type SessionProgress = {
  answered: number;
  correct: number;
  total: number;
  finished: boolean;
};

export type QuizSession = {
  id: string;
  deck_id: string;
  deck_title: string;
  mode: string;
  questions: QuizQuestion[];
  progress: SessionProgress;
};

export type AnswerResult = {
  question_id: string;
  selected_option_id: string;
  correct_option_id: string;
  is_correct: boolean;
  progress: SessionProgress;
};
