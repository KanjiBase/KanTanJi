import type { AnswerInput } from '../api/quiz';
import type { AnswerResult, DeckDetail, QuizSession, SessionProgress } from '../types';
import { tangoToImi, tangoToReading, type AnswerKey } from './generators';
import { creditFor, diffReadings, normaliseReading } from './kana';

/**
 * Running a quiz entirely on the device.
 *
 * Produces the exact shapes the API returns (`QuizSession`, `AnswerResult`), so
 * `useQuizSession` — and therefore `QuizScreen` — does not care whether a
 * session came from the server or from here.
 *
 * Offline sessions are pure practice: `bamboo_awarded` is always 0 and
 * `submission` always null. Nothing is queued, so there is nothing to reconcile
 * when the connection comes back.
 */

type OfflineState = {
  keys: Map<string, AnswerKey>;
  /** Credit earned per question, for the running progress figure. */
  answered: Map<string, number>;
  total: number;
  maxScore: number;
};

/**
 * Only the current session is retained. Quizzes are played one at a time, and
 * keeping a map of every session ever built would leak the answer keys of
 * abandoned ones for the lifetime of the app.
 */
let current: { sessionId: string; state: OfflineState } | null = null;

export class OfflineQuizError extends Error {}

export function buildOfflineSession(
  deck: DeckDetail,
  mode: string,
  questionCount: number,
  choiceCount: number,
): QuizSession {
  const generated =
    mode === 'tango_to_reading'
      ? tangoToReading(deck, questionCount)
      : tangoToImi(deck, questionCount, choiceCount);

  if (generated.questions.length === 0) {
    throw new OfflineQuizError('offline.notEnoughData');
  }

  const sessionId = `offline-${Date.now().toString(36)}`;
  const maxScore = generated.questions.reduce((total, q) => total + q.points, 0);

  current = {
    sessionId,
    state: {
      keys: generated.keys,
      answered: new Map(),
      total: generated.questions.length,
      maxScore,
    },
  };

  return {
    id: sessionId,
    deck_id: deck.id,
    deck_title: deck.title,
    mode,
    answer_type: generated.questions[0].answer_type,
    assignment_id: null,
    questions: generated.questions,
    progress: {
      answered: 0,
      correct: 0,
      score: 0,
      max_score: maxScore,
      total: generated.questions.length,
      finished: false,
    },
  };
}

export function isOfflineSession(sessionId: string): boolean {
  return sessionId.startsWith('offline-');
}

function progressOf(state: OfflineState): SessionProgress {
  const credits = [...state.answered.values()];
  let score = 0;
  let correct = 0;
  for (const [questionId, credit] of state.answered) {
    score += credit * (state.keys.get(questionId)?.points ?? 1);
    if (credit >= 1) correct += 1;
  }
  return {
    answered: credits.length,
    correct,
    score,
    max_score: state.maxScore,
    total: state.total,
    finished: credits.length === state.total,
  };
}

export function gradeOffline(
  sessionId: string,
  questionId: string,
  input: AnswerInput,
): AnswerResult {
  if (!current || current.sessionId !== sessionId) {
    throw new OfflineQuizError('offline.sessionExpired');
  }
  const { state } = current;
  const key = state.keys.get(questionId);
  if (!key) throw new OfflineQuizError('offline.sessionExpired');

  let credit = 0;
  let selectedOptionId: string | null = null;
  let submittedText: string | null = null;
  let diff: AnswerResult['diff'] = [];

  if (key.answerType === 'choice') {
    if (!('optionId' in input)) throw new OfflineQuizError('offline.sessionExpired');
    selectedOptionId = input.optionId;
    credit = input.optionId === key.correctOptionId ? 1 : 0;
  } else {
    const typed = normaliseReading('text' in input ? input.text : '');
    submittedText = typed;
    const { distance, cells } = diffReadings(typed, key.expectedText ?? '');
    diff = cells;
    credit = creditFor(distance);
  }

  state.answered.set(questionId, credit);

  return {
    question_id: questionId,
    answer_type: key.answerType,
    score: credit * key.points,
    points: key.points,
    is_correct: credit >= 1,
    selected_option_id: selectedOptionId,
    correct_option_id: key.correctOptionId,
    submitted_text: submittedText,
    expected_text: key.expectedText,
    diff,
    progress: progressOf(state),
    // Offline practice does not count: no bamboo, nothing filed.
    bamboo_awarded: 0,
    bamboo_balance: null,
    submission: null,
  };
}
