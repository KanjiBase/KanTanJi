import type { AnswerInput } from '../api/quiz';
import type { AboutWord, AnswerResult, DeckDetail, QuizSession, SessionProgress } from '../types';
import {
  imiToReading,
  imiToTango,
  tangoToImi,
  tangoToReading,
  type AnswerKey,
  type PoolOptions,
} from './generators';
import { titleOf } from '../lib/languages';
import { aboutWord } from '../lib/wordAbout';
import { containsKanji, gradeAgainstForms, normaliseReading } from './kana';
import { readingsShown } from './readings';
import { settle, step, type PayoutRules, type PayoutState } from './payout';

/**
 * Running a practice session on the device.
 *
 * Practice always runs here now — online or not — so a connection dropping
 * mid-quiz changes nothing, and there is one code path to get right. Produces
 * the exact shapes the API returns (`QuizSession`, `AnswerResult`), so
 * `useQuizSession` and `QuizScreen` do not care where a session came from.
 *
 * Grading here is a **preview**: it is what the learner sees straight away. The
 * finished session is queued for sync as raw answers (`finishedOperation`) and
 * graded again by the server, which alone decides what bamboo is paid and what
 * the teacher sees. The bamboo shown here is the same calculation — the combo
 * and the penalties of `payout.ts` — so the two agree unless the deck changed
 * in between.
 *
 * Teacher tests never run here: their answer key stays on the server.
 */

/** One answer exactly as given — what is sent to the server to re-grade. */
export type RawAnswer = {
  vocab_id: string;
  /** Word → meaning: the meaning picked, as shown. */
  chosen_meaning?: string;
  /** Meaning → word: the word picked, as written. */
  chosen_word?: string;
  /** Word → reading, and meaning → word written: what was typed. */
  text?: string;
};

type LocalState = {
  deckId: string;
  mode: string;
  assignmentId: string | null;
  pool: PoolOptions;
  /** Meaning → word, written: a word with kanji counts only typed with them. */
  requireKanji: boolean;
  /** What each answer pays, fixed when the session is built. */
  payout: PayoutRules | null;
  /** Right and wrong answers in a row so far. */
  run: PayoutState;
  /** Bamboo per question, in the order answered: negative for a mistake. */
  paid: Map<string, number>;
  startedAt: string;
  keys: Map<string, AnswerKey>;
  /** The KanjiBase word behind each question, where it has one: shown as a link once answered. */
  kanjibase: Map<string, string>;
  /** Notes and examples of the word behind each question, where it has any: shown once answered. */
  about: Map<string, AboutWord>;
  /** Option text by option id, per question — a choice is sent as its text. */
  optionText: Map<string, Map<string, string>>;
  /** Question ids in the order they were asked. */
  order: string[];
  /** Credit earned per question, for the running progress figure. */
  answered: Map<string, number>;
  raw: Map<string, RawAnswer>;
  total: number;
  maxScore: number;
  completedAt: string | null;
};

/**
 * Only the current session is retained. Quizzes are played one at a time, and
 * keeping a map of every session ever built would leak the answer keys of
 * abandoned ones for the lifetime of the app.
 */
let current: { sessionId: string; state: LocalState } | null = null;

export class OfflineQuizError extends Error {}

export type LocalSessionOptions = PoolOptions & {
  /** Set for an attempt at homework: the result is filed when it syncs. */
  assignmentId?: string | null;
  /**
   * What each answer pays (`payoutRules` of the server's garden rules). Left
   * out — a guest, who has no wallet — nothing is shown as paid or taken.
   */
  payout?: PayoutRules | null;
  /**
   * Meaning → word, written: a word written with kanji must be typed with
   * them, its reading no longer counts. Words without kanji are unaffected.
   */
  requireKanji?: boolean;
};

export function buildOfflineSession(
  deck: DeckDetail,
  mode: string,
  questionCount: number,
  choiceCount: number,
  options: LocalSessionOptions = {},
): QuizSession {
  const pool: PoolOptions = {
    lessonKeys: options.lessonKeys && options.lessonKeys.length > 0 ? options.lessonKeys : null,
    maxLevel: options.maxLevel ?? null,
    language: options.language ?? null,
    labels: options.labels && options.labels.length > 0 ? options.labels : null,
  };
  const requireKanji = mode === 'imi_to_reading' && Boolean(options.requireKanji);
  const generated =
    mode === 'tango_to_reading'
      ? tangoToReading(deck, questionCount, pool)
      : mode === 'imi_to_tango'
        ? imiToTango(deck, questionCount, choiceCount, pool)
        : mode === 'imi_to_reading'
          ? imiToReading(deck, questionCount, pool, requireKanji)
          : tangoToImi(deck, questionCount, choiceCount, pool);

  if (generated.questions.length === 0) {
    throw new OfflineQuizError('offline.notEnoughData');
  }

  const sessionId = `offline-${Date.now().toString(36)}`;
  const maxScore = generated.questions.reduce((total, q) => total + q.points, 0);
  const words = new Map(deck.entries.flatMap((entry) => entry.vocab.map((item) => [item.id, item] as const)));
  const kanjibase = new Map<string, string>();
  const about = new Map<string, AboutWord>();
  for (const [questionId, key] of generated.keys) {
    const item = words.get(key.vocabId);
    if (!item) continue;
    if (item.kb_entity_id) kanjibase.set(questionId, item.kb_entity_id);
    const shown = aboutWord(item, pool.language ?? null);
    if (shown) about.set(questionId, shown);
  }

  current = {
    sessionId,
    state: {
      deckId: deck.id,
      mode,
      assignmentId: options.assignmentId ?? null,
      pool,
      requireKanji,
      payout: options.payout ?? null,
      run: { combo: 0, misses: 0 },
      paid: new Map(),
      startedAt: new Date().toISOString(),
      keys: generated.keys,
      kanjibase,
      about,
      optionText: new Map(
        generated.questions.map((q) => [q.id, new Map(q.options.map((o) => [o.id, o.text]))]),
      ),
      order: generated.questions.map((q) => q.id),
      answered: new Map(),
      raw: new Map(),
      total: generated.questions.length,
      maxScore,
      completedAt: null,
    },
  };

  return {
    id: sessionId,
    deck_id: deck.id,
    deck_title: titleOf(deck, pool.language ?? ''),
    mode,
    answer_type: generated.questions[0].answer_type,
    assignment_id: options.assignmentId ?? null,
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

function progressOf(state: LocalState): SessionProgress {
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
  if (state.answered.has(questionId)) throw new OfflineQuizError('offline.sessionExpired');

  let credit = 0;
  let selectedOptionId: string | null = null;
  let submittedText: string | null = null;
  let expectedText = key.expectedText;
  let diff: AnswerResult['diff'] = [];
  let readings: AnswerResult['readings'] = null;

  if (key.answerType === 'choice') {
    if (!('optionId' in input)) throw new OfflineQuizError('offline.sessionExpired');
    selectedOptionId = input.optionId;
    credit = input.optionId === key.correctOptionId ? 1 : 0;
    // Sent as what was shown, not as an id the server never saw: a meaning,
    // or for meaning → word the word itself.
    const chosen = state.optionText.get(questionId)?.get(input.optionId) ?? '';
    state.raw.set(
      questionId,
      state.mode === 'imi_to_tango'
        ? { vocab_id: key.vocabId, chosen_word: chosen }
        : { vocab_id: key.vocabId, chosen_meaning: chosen },
    );
  } else {
    const raw = 'text' in input ? input.text : '';
    const typed = normaliseReading(raw);
    submittedText = typed;
    // The reading first, then any other accepted form (a word's kanji, a
    // synonym) — the order the server tries them in.
    const graded = gradeAgainstForms(raw, [key.expectedText ?? '', ...(key.acceptedForms ?? [])]);
    diff = graded.cells;
    expectedText = graded.comparedWith;
    // A word written the same as another (十分): every reading, the one
    // compared with first, so the screen pairs it with its meaning.
    if (key.readings) readings = readingsShown(key.readings, graded.comparedWith);
    // Nothing typed is no answer, whatever the distance: for a one-kana word
    // the empty string is "one edit away" and would otherwise earn half a
    // point. The server scores it 0, and the preview must agree.
    credit = typed ? graded.credit : 0;
    // With kanji asked for, an answer with none is not "one character off"
    // (め for 目): unless it is an accepted form outright, it earns nothing,
    // and the answer shown is the word as written rather than a synonym.
    if (key.kanjiOnly && credit < 1 && !containsKanji(typed)) {
      credit = 0;
      const model = gradeAgainstForms(raw, [key.expectedText ?? '']);
      diff = model.cells;
      expectedText = model.comparedWith;
    }
    state.raw.set(questionId, { vocab_id: key.vocabId, text: 'text' in input ? input.text : '' });
  }

  state.answered.set(questionId, credit);
  if (state.answered.size === state.total) state.completedAt = new Date().toISOString();
  // In the order answered, as the server pays it when the session syncs.
  const paid = state.payout
    ? step(state.run, credit, state.payout)
    : { amount: 0, multiplier: 1, combo: 0, comboBroken: false };
  state.paid.set(questionId, paid.amount);

  return {
    question_id: questionId,
    answer_type: key.answerType,
    score: credit * key.points,
    points: key.points,
    is_correct: credit >= 1,
    selected_option_id: selectedOptionId,
    correct_option_id: key.correctOptionId,
    submitted_text: submittedText,
    expected_text: expectedText,
    diff,
    answer_word: key.word ?? null,
    readings,
    kb_entity_id: state.kanjibase.get(questionId) ?? null,
    about: state.about.get(questionId) ?? null,
    progress: progressOf(state),
    // A preview of what the server will pay (or take) when this syncs.
    bamboo_awarded: paid.amount,
    bamboo_balance: null,
    combo: paid.combo,
    multiplier: paid.multiplier,
    combo_broken: paid.comboBroken,
    submission: null,
  };
}

/**
 * The finished session as a `practice.finished` operation for the outbox, or
 * `null` while it is still being played. Raw answers in the order asked; no
 * score — the server works that out for itself.
 */
export function finishedOperation(sessionId: string): Record<string, unknown> | null {
  if (!current || current.sessionId !== sessionId) return null;
  const { state } = current;
  if (state.completedAt === null) return null;

  // What the session pays: mistakes cost only what it earned, so never below 0.
  const estimate = settle([...state.paid.values()]).net;

  return {
    deck_id: state.deckId,
    mode: state.mode,
    assignment_id: state.assignmentId,
    // What the session drew from, so the server re-grades against the same
    // pool — and, for homework, checks it is the part the teacher set.
    lesson_keys: state.pool.lessonKeys,
    max_level: state.pool.maxLevel,
    labels: state.pool.labels ?? null,
    meaning_language: state.pool.language,
    // Only when asked for, so the server grades the same forms the device did.
    ...(state.requireKanji ? { require_kanji: true } : {}),
    started_at: state.startedAt,
    completed_at: state.completedAt,
    // Minutes east of UTC when it was finished, so the streak counts the
    // learner's own day rather than the server's.
    utc_offset_minutes: -new Date(Date.parse(state.completedAt)).getTimezoneOffset(),
    answers: state.order.map((id) => state.raw.get(id)).filter(Boolean),
    // Device-only: what the learner was shown, so the garden can count it
    // before the server has confirmed it.
    local_bamboo: estimate,
    local_score: progressOf(state).score,
    local_max_score: state.maxScore,
  };
}
