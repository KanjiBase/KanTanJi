import type { AnswerResult, QuizMode, QuizSession } from '../types';
import { apiRequest } from './client';

export type CreateSessionInput = {
  deckId: string;
  mode?: string;
  questionCount?: number;
  choiceCount?: number;
};

export function createSession(
  { deckId, mode = 'tango_to_imi', questionCount = 10, choiceCount = 4 }: CreateSessionInput,
  signal?: AbortSignal,
): Promise<QuizSession> {
  return apiRequest<QuizSession>('/quiz/sessions', {
    method: 'POST',
    signal,
    body: {
      deck_id: deckId,
      mode,
      question_count: questionCount,
      choice_count: choiceCount,
    },
  });
}

export function fetchSession(sessionId: string, signal?: AbortSignal): Promise<QuizSession> {
  return apiRequest<QuizSession>(`/quiz/sessions/${encodeURIComponent(sessionId)}`, { signal });
}

/** Either `optionId` (choice questions) or `text` (typed readings). */
export type AnswerInput = { optionId: string } | { text: string };

export function submitAnswer(
  sessionId: string,
  questionId: string,
  answer: AnswerInput,
): Promise<AnswerResult> {
  return apiRequest<AnswerResult>(`/quiz/sessions/${sessionId}/answers`, {
    method: 'POST',
    body: {
      question_id: questionId,
      option_id: 'optionId' in answer ? answer.optionId : null,
      text: 'text' in answer ? answer.text : null,
    },
  });
}

export async function listModes(signal?: AbortSignal): Promise<QuizMode[]> {
  const response = await apiRequest<{ modes: QuizMode[] }>('/quiz/modes', { signal });
  return response.modes;
}
