import { useCallback, useEffect, useRef, useState } from 'react';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import { createSession, submitAnswer } from '../api/quiz';
import type { AnswerResult, QuizQuestion, QuizSession } from '../types';

export type QuizStatus = 'loading' | 'ready' | 'error';

export type UseQuizSessionOptions = {
  deckId?: string;
  questionCount?: number;
  choiceCount?: number;
};

/**
 * Owns the whole quiz lifecycle so the screen stays presentational: resolve the
 * deck, create a session, submit answers one at a time and track progress.
 */
export function useQuizSession({
  deckId,
  questionCount = 10,
  choiceCount = 4,
}: UseQuizSessionOptions) {
  const [status, setStatus] = useState<QuizStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<Record<string, AnswerResult>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [attempt, setAttempt] = useState(0);

  const activeRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    activeRequest.current?.abort();
    activeRequest.current = controller;

    setStatus('loading');
    setError(null);
    setSession(null);
    setResults({});
    setIndex(0);

    (async () => {
      try {
        let targetDeck = deckId;
        if (!targetDeck) {
          const decks = await listDecks(controller.signal);
          if (decks.length === 0) throw new ApiError('No decks are available yet.', 404);
          targetDeck = decks[0].id;
        }

        const created = await createSession(
          { deckId: targetDeck, questionCount, choiceCount },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setSession(created);
        setStatus('ready');
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : 'Could not start the test.');
        setStatus('error');
      }
    })();

    return () => controller.abort();
  }, [deckId, questionCount, choiceCount, attempt]);

  const questions: QuizQuestion[] = session?.questions ?? [];
  const question: QuizQuestion | null = questions[index] ?? null;
  const result = question ? (results[question.id] ?? null) : null;
  const correctCount = Object.values(results).filter((item) => item.is_correct).length;
  const isFinished = questions.length > 0 && Object.keys(results).length === questions.length;
  const isLastQuestion = index === questions.length - 1;

  const answer = useCallback(
    async (optionId: string) => {
      if (!session || !question || results[question.id] || isSubmitting) return;
      setIsSubmitting(true);
      try {
        const response = await submitAnswer(session.id, question.id, optionId);
        setResults((current) => ({ ...current, [question.id]: response }));
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Could not submit your answer.');
      } finally {
        setIsSubmitting(false);
      }
    },
    [session, question, results, isSubmitting],
  );

  const next = useCallback(() => {
    setIndex((current) => Math.min(current + 1, questions.length - 1));
  }, [questions.length]);

  const restart = useCallback(() => setAttempt((current) => current + 1), []);

  return {
    status,
    error,
    session,
    question,
    questionNumber: index + 1,
    total: questions.length,
    result,
    correctCount,
    isFinished,
    isLastQuestion,
    isSubmitting,
    answer,
    next,
    restart,
  };
}
