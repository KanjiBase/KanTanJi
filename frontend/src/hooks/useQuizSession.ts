import { useCallback, useEffect, useState } from 'react';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import { createSession, fetchSession, submitAnswer, type AnswerInput } from '../api/quiz';
import { useGarden } from '../context/GardenContext';
import type { AnswerResult, QuizQuestion, QuizSession } from '../types';

export type QuizStatus = 'loading' | 'ready' | 'error';

export type UseQuizSessionOptions = {
  deckId?: string;
  mode?: string;
  questionCount?: number;
  choiceCount?: number;
  /**
   * Resume a session that already exists — how a homework attempt arrives,
   * since the server created it when the student pressed Start.
   */
  sessionId?: string;
};

/**
 * Owns the whole quiz lifecycle so the screen stays presentational: resolve the
 * deck, create a session, submit answers one at a time and track the score.
 */
export function useQuizSession({
  deckId,
  mode = 'tango_to_imi',
  questionCount = 10,
  choiceCount = 4,
  sessionId,
}: UseQuizSessionOptions) {
  const { syncBalance } = useGarden();

  const [status, setStatus] = useState<QuizStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<Record<string, AnswerResult>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    setStatus('loading');
    setError(null);
    setSession(null);
    setResults({});
    setIndex(0);

    (async () => {
      try {
        // A homework attempt is created by the server; everything else starts here.
        if (sessionId) {
          const existing = await fetchSession(sessionId, controller.signal);
          if (controller.signal.aborted) return;
          setSession(existing);
          setStatus('ready');
          return;
        }

        let targetDeck = deckId;
        if (!targetDeck) {
          const decks = await listDecks(controller.signal);
          if (decks.length === 0) throw new ApiError('No decks are available yet.', 404);
          targetDeck = decks[0].id;
        }

        const created = await createSession(
          { deckId: targetDeck, mode, questionCount, choiceCount },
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
  }, [deckId, mode, questionCount, choiceCount, sessionId, attempt]);

  const questions: QuizQuestion[] = session?.questions ?? [];
  const question: QuizQuestion | null = questions[index] ?? null;
  const result = question ? (results[question.id] ?? null) : null;

  const answered = Object.values(results);
  const score = answered.reduce((total, item) => total + item.score, 0);
  const bambooEarned = answered.reduce((total, item) => total + item.bamboo_awarded, 0);
  const isFinished = questions.length > 0 && answered.length === questions.length;
  const isLastQuestion = index === questions.length - 1;
  //-- Points available. Equals the question count unless a teacher weighted them.
  const maxScore = questions.reduce((total, item) => total + (item.points ?? 1), 0);
  //-- Filed with the teacher on the last answer of a homework attempt.
  const submission = answered.find((item) => item.submission !== null)?.submission ?? null;

  const answer = useCallback(
    async (input: AnswerInput) => {
      if (!session || !question || results[question.id] || isSubmitting) return;
      setIsSubmitting(true);
      setError(null);
      try {
        const response = await submitAnswer(session.id, question.id, input);
        setResults((current) => ({ ...current, [question.id]: response }));
        // Keep the bamboo shown in the header honest as rewards come in.
        if (response.bamboo_balance !== null) syncBalance(response.bamboo_balance);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Could not submit your answer.');
      } finally {
        setIsSubmitting(false);
      }
    },
    [session, question, results, isSubmitting, syncBalance],
  );

  const answerChoice = useCallback((optionId: string) => answer({ optionId }), [answer]);
  const answerText = useCallback((text: string) => answer({ text }), [answer]);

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
    score,
    maxScore,
    submission,
    bambooEarned,
    isFinished,
    isLastQuestion,
    isSubmitting,
    answerChoice,
    answerText,
    next,
    restart,
  };
}
