import { API_ORIGIN } from '../../config/env';
import {
  GameApiError,
  type AnswerRequest,
  type AnswerResult,
  type Amount,
  type Currency,
  type GameApi,
  type GameDeck,
  type GameQuestion,
  type Hint,
  type Me,
  type QuestionRequest,
  type SessionFinished,
  type SessionStart,
  type SessionStarted,
} from './types';

/**
 * The server's external API (`/api/ext/v1`), with a personal token or the
 * app's own sign-in. The reference client for outside games, and the in-app
 * games' way to play against the server.
 */
export function httpGameApi(token: () => string | null, base = `${API_ORIGIN}/api/ext/v1`): GameApi {
  async function call<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = { Accept: 'application/json' };
    const bearer = token();
    if (bearer) headers.Authorization = `Bearer ${bearer}`;
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const response = await fetch(`${base}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!response.ok) {
      const detail = await response.json().then((payload) => payload?.detail, () => null);
      throw new GameApiError(typeof detail === 'string' ? detail : `HTTP ${response.status}`, response.status);
    }
    return (await response.json()) as T;
  }
  const session = (id: string) => `/sessions/${encodeURIComponent(id)}`;

  return {
    me: () => call<Me>('GET', '/me'),
    currencies: () => call<Currency[]>('GET', '/currencies'),
    wallet: async () => (await call<{ balances: Amount[] }>('GET', '/wallet')).balances,
    decks: () => call<GameDeck[]>('GET', '/decks'),
    start: (request: SessionStart) => call<SessionStarted>('POST', '/sessions', request),
    ask: (id: string, request: QuestionRequest) => call<GameQuestion>('POST', `${session(id)}/questions`, request),
    hint: (id: string, item: string) => call<Hint>('POST', `${session(id)}/hints`, { item }),
    answer: (id: string, request: AnswerRequest) => call<AnswerResult>('POST', `${session(id)}/answers`, request),
    finish: (id: string) => call<SessionFinished>('POST', `${session(id)}/finish`),
  };
}
