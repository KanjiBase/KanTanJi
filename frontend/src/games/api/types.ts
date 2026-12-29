/**
 * What a game talks to: the external API's contract (`docs/ext-api.md`).
 *
 * Two implementations: `local.ts`, on the device itself (offline, no token,
 * handed in through the outbox like any practice), and `http.ts`, the
 * server's `/api/ext/v1`. A game written against this runs on either.
 */

import type { Standing } from '../../lib/queue';
import type { QuestionPrompt, QuizOption } from '../../types';

export type GameSkill = 'meaning' | 'reading' | 'recall';
export type GameForm = 'choice' | 'typed';
export type Mix = 'mixed' | 'review' | 'new';

export type Amount = { currency: string; amount: number };

export type Me = { display_name: string; scopes: string[]; app: string | null };

export type Currency = { id: string; name: string; daily_limit: number; sellable: boolean };

export type GameDeck = { id: string; title: string };

export type SessionStart = {
  app?: string;
  /** Omitted: the decks practised most recently, then the rest as `decks()` lists them, five at most. */
  deck_ids?: string[];
  lesson_keys?: string[] | null;
  size?: number;
  skills?: GameSkill[];
  forms?: GameForm[];
  mix?: Mix;
  language?: string | null;
  utc_offset_minutes?: number;
};

export type WordKind = 'noun' | 'verb' | 'adjective' | 'other';

/** What a game may draw from an item without learning its answer (`docs/ext-api.md`, "Traits"). */
export type ItemTraits = {
  kind: WordKind;
  /** 1–5, from where the word stands in its course. */
  level: number;
  /** One opaque id per kanji of the word, drawn afresh for each session. */
  families: string[];
};

/** `traits` is null only in sessions a server started before items had them. */
export type SessionItem = { item: string; standing: Standing; traits: ItemTraits | null };

/** A new word shown before it is asked; a right answer on it then counts at most half. */
export type Hint = { item: string; surface: string; reading: string; meaning: string };

export type SessionStarted = { session_id: string; expires_at: string; items: SessionItem[] };

export type QuestionRequest = { item: string; skill: GameSkill; form: GameForm; options?: number };

/** What is shown: the word (its reading empty when that is the answer), or for recall only its meaning. */
export type GamePrompt = QuestionPrompt;
export type GameOption = Pick<QuizOption, 'id' | 'text'> & Partial<Pick<QuizOption, 'segments'>>;

export type GameQuestion = {
  question_id: string;
  item: string;
  skill: GameSkill;
  form: GameForm;
  prompt: GamePrompt;
  options: GameOption[];
  typed_input: 'kana' | 'text';
};

export type AnswerRequest = { question_id: string; option_id?: string | null; text?: string | null; ms?: number };

export type AnswerResult = {
  question_id: string;
  credit: number;
  counts: number;
  moves_schedule: boolean;
  solution: { surface: string; reading: string; meaning: string; correct_option_id: string | null };
};

export type SessionFinished = {
  rewards: Amount[];
  balances: Amount[];
  capped: boolean;
  progress: { item: string; skill: string; standing: Standing }[];
};

/** A refusal, with the HTTP status it means (`docs/ext-api.md`, "Errors"). */
export class GameApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export interface GameApi {
  me(): Promise<Me>;
  currencies(): Promise<Currency[]>;
  wallet(): Promise<Amount[]>;
  decks(): Promise<GameDeck[]>;
  start(request: SessionStart): Promise<SessionStarted>;
  ask(sessionId: string, request: QuestionRequest): Promise<GameQuestion>;
  hint(sessionId: string, item: string): Promise<Hint>;
  answer(sessionId: string, request: AnswerRequest): Promise<AnswerResult>;
  finish(sessionId: string): Promise<SessionFinished>;
}
