import { useCallback, useEffect, useRef, useState } from 'react';

import { ApiError } from '../api/client';
import { fetchDeck, listDecks } from '../api/decks';
import { fetchSession, submitTest, type AnswerInput } from '../api/quiz';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import type { ExerciseOptions, GradedExercise } from '../exercises/base';
import { DEFAULT_MODE, getGraded } from '../exercises/registry';
import { useI18n } from '../i18n';
import { keepStrokes } from '../api/strokes';
import { dealPlan } from '../lib/practicePlan';
import { partsOf, pickSet, type PracticeSet } from '../lib/practiceSet';
import type { PracticeSetup } from '../lib/preferences';
import { DEFAULT_SIZE, withOutlines, type Picked } from '../lib/today';
import type { FlashCard } from '../offline/cards';
import type { Rating } from '../offline/fsrs';
import { cachedDeckList, getOfflineDeck } from '../offline/cache';
import { shuffle, type WordChoice } from '../offline/generators';
import { enqueue, operation } from '../offline/outbox';
import { payoutRules, settle } from '../offline/payout';
import { keepPractice } from '../offline/schedule';
import {
  buildMixedSession,
  buildOfflineSession,
  finishedOperation,
  gradeOffline,
  isOfflineSession,
  OfflineQuizError,
  stopSession,
} from '../offline/session';
import { useCardHandIn, type CardsDone } from './useCardHandIn';
import { useDeal } from './useDeal';
import type {
  AnswerResult,
  DeckDetail,
  QuizQuestion,
  QuizSession,
  ResultsRelease,
  ReviewQuestion,
  SubmissionSummary,
} from '../types';

export type QuizStatus = 'loading' | 'ready' | 'error';

/** One screen of a session: a question, by its place, or a flash card among them. */
type Step = { question: number } | { card: FlashCard };

const isTestMode = (session: QuizSession | null) => session?.mode === 'test';

export type UseQuizSessionOptions = {
  deckId?: string;
  mode?: string;
  /** A set the app picks instead of a deck, and for `items` which. */
  set?: PracticeSet;
  size?: number;
  items?: string[];
  /** A practice put together by hand: any exercises out of any decks, cards among them. */
  plan?: PracticeSetup;
  questionCount?: number;
  choiceCount?: number;
  /**
   * Resume a session the server created — how a teacher's test arrives, since
   * its answer key never leaves the server.
   */
  sessionId?: string;
  /** Deck homework, played on the device and filed with the teacher on sync. */
  assignmentId?: string;
  /** The part of the homework. */
  stepId?: string;
  /** Course decks: only these lessons (missing = all of them). */
  lessonKeys?: string[];
  /** Only words up to this importance level (missing = every word). */
  maxLevel?: number;
  /** Only words with one of these tags (missing = any word). */
  labels?: string[];
  /** Which words besides, as a step of a class chooses them. */
  words?: WordChoice;
  /** The exercise's switches that are on. */
  options?: ExerciseOptions;
  /** The language meanings are shown in (missing = the one chosen in Settings). */
  meaningLanguage?: string;
};

/**
 * The deck to play: as the server has it when online, the device's copy when not.
 *
 * Online, the copy is revalidated (`fetchDeck` sends its ETag, so an unchanged
 * deck costs an empty 304) — a copy downloaded before the deck was edited, by
 * its owner in the deck editor or by KanjiBase, would otherwise play old words
 * and lessons that the server, re-grading the session, no longer has. Offline,
 * or if the request fails, the copy is used as it is.
 */
async function resolveDeck(deckId: string | undefined, signal: AbortSignal, online: boolean): Promise<DeckDetail> {
  let target = deckId;
  if (!target) {
    const decks = (await cachedDeckList()) ?? (await listDecks(signal));
    if (decks.length === 0) throw new ApiError('No decks are available yet.', 404);
    target = decks[0].id;
  }
  const local = online ? null : await getOfflineDeck(target);
  if (local) return local;
  try {
    // Falls back to the device's copy by itself when the request cannot be made.
    return await fetchDeck(target, signal);
  } catch (error) {
    if (error instanceof ApiError && error.isNetworkError) {
      throw new OfflineQuizError('offline.noSavedDeck');
    }
    throw error;
  }
}

/**
 * Owns the whole quiz lifecycle so the screen stays presentational: resolve the
 * deck, build a session, grade answers one at a time and track the score.
 *
 * Practice and deck homework run entirely on the device (`offline/session.ts`)
 * whether or not there is a connection, and the finished session is queued
 * for sync. Only a teacher's test goes to the server: its answers are
 * collected here and handed in as one paper.
 */
export function useQuizSession({
  deckId,
  mode = DEFAULT_MODE,
  set,
  size = DEFAULT_SIZE,
  items,
  plan,
  questionCount = 10,
  choiceCount = 4,
  sessionId,
  assignmentId,
  stepId,
  lessonKeys,
  maxLevel,
  labels,
  words,
  options,
  meaningLanguage: sessionLanguage,
}: UseQuizSessionOptions) {
  const { syncBalance, rules } = useGarden();
  const { isAuthenticated } = useAuth();
  const { requestSync } = useSync();
  const { t, meaningLanguage: ownLanguage } = useI18n();
  const meaningLanguage = sessionLanguage ?? ownLanguage;
  //-- A stable key for the lesson choice, so a new array with the same lessons
  //-- does not rebuild the session.
  const lessonKey = lessonKeys && lessonKeys.length > 0 ? [...lessonKeys].sort().join('|') : '';
  //-- The same for the tags. A tab cannot appear in a tag (they are trimmed).
  const labelKey = labels && labels.length > 0 ? [...labels].sort().join('\t') : '';
  const itemKey = JSON.stringify(items ?? []);
  const planKey = plan ? JSON.stringify(plan) : '';
  //-- Read when the session is built: a sync must not pick the set again.
  const readDeal = useDeal();
  const read = useRef(readDeal);
  read.current = readDeal;
  const dealReady = !(set || plan) || readDeal !== null;
  const wordKey = JSON.stringify(words ?? {});
  //-- And for the exercise's switches: those that are on.
  const optionKey = Object.keys(options ?? {}).filter((key) => options?.[key]).sort().join('|');
  //-- Read when a session is built, so what an answer pays cannot change
  //-- mid-quiz when a sync brings new rules.
  const payout = useRef(payoutRules(rules));
  payout.current = payoutRules(rules);
  //-- Read when the deck is loaded: a connection that comes and goes mid-quiz
  //-- must not rebuild the session.
  const { isOnline } = useNetwork();
  const online = useRef(isOnline);
  online.current = isOnline;
  //-- Set once the finished session is in the outbox.
  const [isQueued, setIsQueued] = useState(false);

  const [status, setStatus] = useState<QuizStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [index, setIndex] = useState(0);
  const [steps, setSteps] = useState<Step[]>([]);
  const { begin: beginCards, rate: keepCard, file: fileCards } = useCardHandIn();
  const [cardsRated, setCardsRated] = useState(0);
  const [cardsDone, setCardsDone] = useState<CardsDone | null>(null);
  //-- Ended before its last question: only what was answered was asked.
  const [stopped, setStopped] = useState(false);
  const [results, setResults] = useState<Record<string, AnswerResult>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [attempt, setAttempt] = useState(0);
  //-- Set by a test submission, where these are session-level rather than
  //-- accumulated one answer at a time.
  const [submissionOverride, setSubmissionOverride] = useState<SubmissionSummary | null>(null);
  const [bambooOverride, setBambooOverride] = useState<number | null>(null);
  //-- A handed-in test: the paper as it was marked, for the results list.
  const [review, setReview] = useState<ReviewQuestion[]>([]);
  //-- Whether that paper may be read yet; when not, the marks come back
  //-- without the questions, and the score as a total.
  const [release, setRelease] = useState<ResultsRelease | null>(null);
  const [scoreOverride, setScoreOverride] = useState<number | null>(null);
  //-- Practice stays on the last question after it is answered, so its right
  //-- answer can be seen; the results follow on "See results".
  const [resultsShown, setResultsShown] = useState(false);

  useEffect(() => {
    if (!dealReady) return;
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
    setReview([]);
    setRelease(null);
    setScoreOverride(null);
    setIsQueued(false);
    setResultsShown(false);
    setCardsRated(0);
    setCardsDone(null);
    setStopped(false);
    /** Every question in its order, with the cards anywhere among them. */
    const play = (built: QuizSession, cards: FlashCard[] = []) => {
      const places = shuffle([...built.questions.map(() => null), ...cards]);
      let question = -1;
      setSteps(places.map((card): Step => (card ? { card } : { question: (question += 1) })));
      setSession(built);
      setStatus('ready');
    };

    (async () => {
      try {
        // A test is created by the server, which keeps its answer key.
        if (sessionId) {
          const existing = await fetchSession(sessionId, controller.signal);
          if (controller.signal.aborted) return;
          play(existing);
          return;
        }

        const switches = Object.fromEntries(optionKey.split('|').filter(Boolean).map((key) => [key, true]));
        // Guests have no wallet: nothing is paid, nothing taken.
        const pays = isAuthenticated ? payout.current : null;
        if (planKey) {
          const wanted = JSON.parse(planKey) as PracticeSetup;
          const deal = await read.current!(wanted.count);
          if (controller.signal.aborted) return;
          const picked = dealPlan(wanted, deal, { ...deal, language: meaningLanguage });
          const graded = picked.filter((one): one is Picked<GradedExercise> => !one.exercise.selfGraded);
          const cards = withOutlines(picked.filter((one): one is FlashCard => one.exercise.selfGraded), deal.schedule);
          const drawn = cards.filter((card) => card.exercise.drawn).map((card) => card.item.id);
          if (drawn.length) void keepStrokes(drawn).catch(() => undefined);
          beginCards();
          play(buildMixedSession(partsOf(graded, deal.decks), choiceCount, { payout: pays, language: meaningLanguage, options: wanted.options, mixed: true }), cards);
          return;
        }
        if (set) {
          const exercise = getGraded(mode);
          if (!exercise) throw new OfflineQuizError('offline.unknownExercise');
          const deal = await read.current!(size);
          if (controller.signal.aborted) return;
          const picked = pickSet(set, [exercise], deal, JSON.parse(itemKey) as string[]);
          play(buildMixedSession(partsOf(picked, deal.decks), choiceCount, { payout: pays, language: meaningLanguage, options: switches }));
          return;
        }

        const deck = await resolveDeck(deckId, controller.signal, online.current);
        if (controller.signal.aborted) return;
        const built = buildOfflineSession(deck, mode, questionCount, choiceCount, {
          assignmentId: assignmentId ?? null,
          stepId: stepId || null,
          payout: pays,
          lessonKeys: lessonKey ? lessonKey.split('|') : null,
          maxLevel: maxLevel ?? null,
          labels: labelKey ? labelKey.split('\t') : null,
          ...(JSON.parse(wordKey) as WordChoice),
          language: meaningLanguage,
          options: switches,
        });
        play(built);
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
    // Deliberately not keyed on the connection: losing it mid-quiz changes
    // nothing, because nothing here needs it.
  }, [
    deckId,
    mode,
    set,
    size,
    itemKey,
    planKey,
    dealReady,
    beginCards,
    questionCount,
    choiceCount,
    sessionId,
    assignmentId,
    stepId,
    lessonKey,
    maxLevel,
    labelKey,
    wordKey,
    optionKey,
    meaningLanguage,
    attempt,
    isAuthenticated,
    t,
  ]);

  const all: QuizQuestion[] = session?.questions ?? [];
  const questions = stopped ? all.filter((item) => results[item.id]) : all;
  const step = steps[index];
  const question: QuizQuestion | null = step && 'question' in step ? (all[step.question] ?? null) : null;
  const card = step && 'card' in step ? step.card : null;
  const result = question ? (results[question.id] ?? null) : null;

  const answered = Object.values(results);
  const score = scoreOverride ?? answered.reduce((total, item) => total + item.score, 0);
  //-- Mistakes cost only what the session earned: the total never goes below 0.
  const totals = settle(answered.map((item) => item.bamboo_awarded));
  const bambooEarned = bambooOverride ?? totals.net;
  const cardCount = steps.filter((one) => 'card' in one).length;
  const allAnswered = stopped || (questions.length > 0 && answered.length === questions.length && cardsRated === cardCount);
  //-- The combo: right answers in a row after the latest answer, the best of
  //-- the session, and what mistakes cost. Practice only.
  const latest = [...questions].reverse().find((item) => results[item.id])?.id;
  const combo = latest ? (results[latest].combo ?? 0) : 0;
  const bestCombo = answered.reduce((best, item) => Math.max(best, item.combo ?? 0), 0);
  const lostToMistakes = totals.lostToMistakes;
  //-- A handed-in test goes straight to its marks: there is no single "last
  //-- question" to dwell on.
  const isFinished = allAnswered && (resultsShown || isTestMode(session));
  // The cards are handed in when the session ends, however it does.
  useEffect(() => {
    if (isFinished && cardsRated > 0) void fileCards().then((done) => setCardsDone((before) => before ?? done));
  }, [isFinished, cardsRated, fileCards]);
  const isLastQuestion = index === steps.length - 1;
  //-- Points available. Equals the question count unless a teacher weighted them.
  const maxScore = questions.reduce((total, item) => total + (item.points ?? 1), 0);
  //-- Filed with the teacher on the last answer of a homework attempt.
  const submission =
    submissionOverride ?? answered.find((item) => item.submission !== null)?.submission ?? null;

  /** Hand the graded part in, once every question of it is answered. */
  const handIn = useCallback(async () => {
    const finished = session && finishedOperation(session.id);
    if (!finished) return;
    if (isAuthenticated) {
      await enqueue('practice.finished', finished);
      setIsQueued(true);
      requestSync();
    } else {
      // Guests have no account: only the device remembers what they know.
      await keepPractice([operation('practice.finished', finished)]);
    }
  }, [session, isAuthenticated, requestSync]);

  const answer = useCallback(
    async (input: AnswerInput) => {
      if (!session || !question || results[question.id] || isSubmitting) return;
      setIsSubmitting(true);
      setError(null);
      try {
        // Built here, so graded here. A server session only ever reaches this
        // hook as a test, which is answered through `draftAnswer` instead.
        if (!isOfflineSession(session.id)) return;
        const response = gradeOffline(session.id, question.id, input);
        setResults((current) => ({ ...current, [question.id]: response }));

        await handIn();
      } catch (err) {
        if (err instanceof OfflineQuizError) setError(t(err.message as never));
        else setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        setIsSubmitting(false);
      }
    },
    [session, question, results, isSubmitting, handIn, t],
  );

  const rateCard = (rating: Rating) => {
    if (!card || stopped) return;
    keepCard({ card, rating });
    setCardsRated((count) => count + 1);
    if (index < steps.length - 1) setIndex(index + 1);
    else setResultsShown(true);
  };

  /** End here: what was answered and rated counts. */
  const stop = async () => {
    if (!session || stopped) return;
    const complete = Object.keys(results).length === all.length;
    if (!complete) {
      stopSession(session.id);
      await handIn();
    }
    setStopped(true);
    setResultsShown(true);
  };

  /**
   * A test is answered differently: nothing is sent until the paper is handed
   * in, so the student can go back and change their mind without the server
   * telling them what was right.
   */
  const isTest = isTestMode(session);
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
      // A test that holds its answers back sends no marks question by
      // question: each question is then only "handed in", and the score is
      // the total the server gives.
      const held = marked.results.length === 0;
      const marks = held
        ? session.questions.map((question) => ({
            question_id: question.id,
            answer_type: question.answer_type,
            score: 0,
            points: question.points ?? 1,
            is_correct: false,
            selected_option_id: null,
            correct_option_id: null,
            submitted_text: null,
            expected_text: null,
            diff: [],
          }))
        : marked.results;
      setScoreOverride(held ? marked.progress.score : null);
      setRelease(marked.release ?? null);
      setResults(
        Object.fromEntries(
          marks.map((item) => [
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
      setReview(marked.review ?? []);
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
      setIndex(Math.max(0, Math.min(position, steps.length - 1)));
    },
    [steps.length],
  );

  const next = useCallback(() => {
    // Past the last question there is nowhere to go but the results.
    if (index >= steps.length - 1) {
      if (allAnswered) setResultsShown(true);
      return;
    }
    setIndex(index + 1);
  }, [index, steps.length, allAnswered]);

  const restart = useCallback(() => setAttempt((current) => current + 1), []);

  return {
    status,
    error,
    session,
    question,
    /** A flash card is on, instead of a question. */
    card,
    rateCard,
    /** The cards of the session, once they are handed in. */
    cardsDone,
    stop,
    /** Whether there is anything to end it with. */
    canStop: answered.length + cardsRated > 0,
    questionNumber: index + 1,
    total: steps.length,
    result,
    score,
    maxScore,
    submission,
    bambooEarned,
    /** Right answers in a row, as of the latest answer. */
    combo,
    bestCombo,
    /** Bamboo mistakes took this session, as a positive number. */
    lostToMistakes,
    isFinished,
    isLastQuestion,
    isSubmitting,
    /** True when this session was built on the device (all practice is). */
    isLocal: session !== null && isOfflineSession(session.id),
    /** The finished session is queued to be handed in at the next sync. */
    isQueued,
    answer,
    next,
    restart,
    /** True for a teacher's test: answers are collected, then handed in. */
    isTest,
    /** What has been picked so far, by question id. Tests only. */
    draft,
    draftAnswer,
    submitPaper,
    isSubmitted,
    /** A handed-in test, question by question, as it was marked. */
    review,
    /** Whether that paper may be read yet, and if not, when. */
    release,
    goTo,
    canGoBack: index > 0,
  };
}
