import { useCallback, useEffect, useState } from 'react';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import {
  createSession,
  fetchSession,
  submitAnswer,
  submitTest,
  type AnswerInput,
} from '../api/quiz';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useI18n } from '../i18n';
import { getOfflineDeck, offlineDecks } from '../offline/cache';
import {
  buildOfflineSession,
  gradeOffline,
  isOfflineSession,
  OfflineQuizError,
} from '../offline/session';
import type {
  AnswerResult,
  QuizQuestion,
  QuizSession,
  SubmissionSummary,
} from '../types';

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
  const { isOnline } = useNetwork();
  const { t } = useI18n();

  const [status, setStatus] = useState<QuizStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<Record<string, AnswerResult>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [attempt, setAttempt] = useState(0);
  //-- Set by a test submission, where these are session-level rather than
  //-- accumulated one answer at a time.
  const [submissionOverride, setSubmissionOverride] = useState<SubmissionSummary | null>(null);
  const [bambooOverride, setBambooOverride] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    setStatus('loading');
    setError(null);
    setSession(null);
    setResults({});
    setIndex(0);
    setDraft({});
    setIsSubmitted(false);
    setSubmissionOverride(null);
    setBambooOverride(null);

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

        // Offline: generate and grade on the device from a saved deck. Homework
        // never reaches here — an attempt always has a server-made sessionId.
        if (!isOnline) {
          const deck = deckId ? await getOfflineDeck(deckId) : (await offlineDecks())[0] ?? null;
          if (controller.signal.aborted) return;
          if (!deck) throw new OfflineQuizError('offline.noSavedDeck');
          const built = buildOfflineSession(deck, mode, questionCount, choiceCount);
          setSession(built);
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
        // Offline errors carry an i18n key rather than a sentence, because they
        // are ours rather than the server's.
        if (err instanceof OfflineQuizError) setError(t(err.message as never));
        else setError(err instanceof ApiError ? err.message : t('quiz.couldNotStart'));
        setStatus('error');
      }
    })();

    return () => controller.abort();
  }, [deckId, mode, questionCount, choiceCount, sessionId, attempt, isOnline, t]);

  const questions: QuizQuestion[] = session?.questions ?? [];
  const question: QuizQuestion | null = questions[index] ?? null;
  const result = question ? (results[question.id] ?? null) : null;

  const answered = Object.values(results);
  const score = answered.reduce((total, item) => total + item.score, 0);
  const bambooEarned =
    bambooOverride ?? answered.reduce((total, item) => total + item.bamboo_awarded, 0);
  const isFinished = questions.length > 0 && answered.length === questions.length;
  const isLastQuestion = index === questions.length - 1;
  //-- Points available. Equals the question count unless a teacher weighted them.
  const maxScore = questions.reduce((total, item) => total + (item.points ?? 1), 0);
  //-- Filed with the teacher on the last answer of a homework attempt.
  const submission =
    submissionOverride ?? answered.find((item) => item.submission !== null)?.submission ?? null;

  const answer = useCallback(
    async (input: AnswerInput) => {
      if (!session || !question || results[question.id] || isSubmitting) return;
      setIsSubmitting(true);
      setError(null);
      try {
        // Offline sessions were built here, so they are graded here too.
        const response = isOfflineSession(session.id)
          ? gradeOffline(session.id, question.id, input)
          : await submitAnswer(session.id, question.id, input);
        setResults((current) => ({ ...current, [question.id]: response }));
        // Keep the bamboo shown in the header honest as rewards come in.
        if (response.bamboo_balance !== null) syncBalance(response.bamboo_balance);
      } catch (err) {
        if (err instanceof OfflineQuizError) setError(t(err.message as never));
        else setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        setIsSubmitting(false);
      }
    },
    [session, question, results, isSubmitting, syncBalance, t],
  );

  const answerChoice = useCallback((optionId: string) => answer({ optionId }), [answer]);
  const answerText = useCallback((text: string) => answer({ text }), [answer]);

  /**
   * A test is answered differently: nothing is sent until the paper is handed
   * in, so the student can go back and change their mind without the server
   * telling them what was right.
   */
  const isTest = session?.mode === 'test';
  const [draft, setDraft] = useState<Record<string, AnswerInput>>({});
  const [isSubmitted, setIsSubmitted] = useState(false);

  const draftAnswer = useCallback((questionId: string, input: AnswerInput) => {
    setDraft((current) => ({ ...current, [questionId]: input }));
  }, []);

  const submitPaper = useCallback(async () => {
    if (!session || isSubmitting || isSubmitted) return;
    setIsSubmitting(true);
    setError(null);
    try {
      const marked = await submitTest(
        session.id,
        session.questions.map((question) => {
          const input = draft[question.id];
          return {
            questionId: question.id,
            optionId: input && 'optionId' in input ? input.optionId : undefined,
            text: input && 'text' in input ? input.text : undefined,
          };
        }),
      );
      // Fold the marks into the same shape the practice path produces, so the
      // results screen does not need to know which way the answers arrived.
      setResults(
        Object.fromEntries(
          marked.results.map((item) => [
            item.question_id,
            {
              ...item,
              progress: marked.progress,
              bamboo_awarded: 0,
              bamboo_balance: marked.bamboo_balance,
              submission: null,
            } as AnswerResult,
          ]),
        ),
      );
      setSubmissionOverride(marked.submission);
      setBambooOverride(marked.bamboo_awarded);
      setIsSubmitted(true);
      if (marked.bamboo_balance !== null) syncBalance(marked.bamboo_balance);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setIsSubmitting(false);
    }
  }, [session, draft, isSubmitting, isSubmitted, syncBalance, t]);

  const goTo = useCallback(
    (position: number) => {
      setIndex(Math.max(0, Math.min(position, questions.length - 1)));
    },
    [questions.length],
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
    score,
    maxScore,
    submission,
    bambooEarned,
    isFinished,
    isLastQuestion,
    isSubmitting,
    /** True when this session was generated on the device, so nothing counts. */
    isOffline: session !== null && isOfflineSession(session.id),
    answerChoice,
    answerText,
    next,
    restart,
    /** True for a teacher's test: answers are collected, then handed in. */
    isTest,
    /** What has been picked so far, by question id. Tests only. */
    draft,
    draftAnswer,
    submitPaper,
    isSubmitted,
    goTo,
    canGoBack: index > 0,
  };
}
