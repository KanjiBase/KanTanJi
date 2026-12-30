import type { AnswerInput } from '../api/quiz';
import type { AboutWord, AnswerResult, DeckDetail, QuizQuestion, QuizSession, SessionProgress } from '../types';
import type { GradedExercise, ExerciseOptions, RawAnswer } from '../exercises/base';
import { itemRef } from '../exercises/items';
import { getGraded, optionsFor } from '../exercises/registry';
import { shuffle, type AnswerKey, type PoolOptions } from './generators';
import { titleOf } from '../lib/languages';
import type { Reviewed } from '../lib/schedule';
import { aboutWord } from '../lib/wordAbout';
import { normaliseReading } from './kana';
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

type LocalState = {
  parts: SessionPart[];
  /** What each question is about, and the deck and exercise it came from. */
  asked: Map<string, { deckId: string; exercise: GradedExercise; item: string }>;
  assignmentId: string | null;
  stepId: string | null;
  language: string | null;
  /** The exercises' switches that are on. */
  options: ExerciseOptions;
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

type SharedOptions = {
  /** Which language's meanings are used. Left out: the primary one. */
  language?: string | null;
  /** Set for an attempt at homework: the result is filed when it syncs. */
  assignmentId?: string | null;
  /** The part of it. */
  stepId?: string | null;
  /**
   * What each answer pays (`payoutRules` of the server's garden rules). Left
   * out — a guest, who has no wallet — nothing is shown as paid or taken.
   */
  payout?: PayoutRules | null;
  /** The exercises' switches; each takes only its own. */
  options?: ExerciseOptions;
  /** Asks everything in any order, instead of deck by deck. */
  mixed?: boolean;
};

export type LocalSessionOptions = PoolOptions & SharedOptions;

/** One deck of a session: the part of it in play, and what is asked of it. */
export type SessionPart = {
  deck: DeckDetail;
  pool?: Omit<PoolOptions, 'language'>;
  /** `first`: the words this one asks, before any other of the part. */
  exercises: { mode: string; questionCount: number; first?: string[] }[];
};

/** A session of one deck and one exercise. */
export function buildOfflineSession(
  deck: DeckDetail,
  mode: string,
  questionCount: number,
  choiceCount: number,
  { lessonKeys, maxLevel, labels, characters, readableTo, wordIds, first, ...shared }: LocalSessionOptions = {},
): QuizSession {
  const pool = { lessonKeys, maxLevel, labels, characters, readableTo, wordIds, first };
  const part = { deck, pool, exercises: [{ mode, questionCount }] };
  return buildMixedSession([part], choiceCount, shared);
}

/**
 * A session of any decks and exercises, asked in the order given. The server
 * takes an item once per exercise, so one that several decks have is asked
 * only from the first.
 */
export function buildMixedSession(
  given: SessionPart[],
  choiceCount: number,
  shared: SharedOptions = {},
): QuizSession {
  const language = shared.language ?? null;
  const parts = given.map(({ deck, pool, exercises }) => ({
    deck,
    exercises,
    pool: {
      lessonKeys: pool?.lessonKeys?.length ? pool.lessonKeys : null,
      maxLevel: pool?.maxLevel ?? null,
      labels: pool?.labels?.length ? pool.labels : null,
      characters: pool?.characters?.length ? pool.characters : null,
      readableTo: pool?.readableTo ?? null,
      wordIds: pool?.wordIds?.length ? pool.wordIds : null,
      first: pool?.first ?? null,
    },
  }));

  let questions: QuizQuestion[] = [];
  const keys: LocalState['keys'] = new Map();
  const asked: LocalState['asked'] = new Map();
  const kanjibase = new Map<string, string>();
  const about = new Map<string, AboutWord>();
  const taken = new Set<string>();
  let options: ExerciseOptions = {};
  for (const { deck, pool, exercises } of parts) {
    const words = new Map(deck.entries.flatMap((entry) => entry.vocab.map((word) => [word.id, word] as const)));
    for (const { mode, questionCount, first } of exercises) {
      const exercise = getGraded(mode);
      if (!exercise) throw new OfflineQuizError('offline.unknownExercise');
      const own = optionsFor(exercise, shared.options ?? {});
      options = { ...options, ...own };
      const generated = exercise.build({
        deck,
        pool: { ...pool, first: first ?? pool.first, language },
        questionCount,
        choiceCount,
        options: own,
      });
      const before = new Set(taken);
      for (const question of generated.questions) {
        const key = generated.keys.get(question.id)!;
        const word = words.get(key.vocabId)!;
        const item = itemRef(word);
        if (before.has(`${mode} ${item}`)) continue;
        taken.add(`${mode} ${item}`);
        questions.push({ ...question, index: questions.length, mode });
        keys.set(question.id, key);
        asked.set(question.id, { deckId: deck.id, exercise, item });
        if (word.kb_entity_id) kanjibase.set(question.id, word.kb_entity_id);
        const shown = aboutWord(word, language);
        if (shown) about.set(question.id, shown);
      }
    }
  }

  if (questions.length === 0) {
    throw new OfflineQuizError('offline.notEnoughData');
  }
  if (shared.mixed) questions = shuffle(questions).map((question, index) => ({ ...question, index }));

  const sessionId = `offline-${Date.now().toString(36)}`;
  const maxScore = questions.reduce((total, q) => total + q.points, 0);

  current = {
    sessionId,
    state: {
      parts,
      asked,
      assignmentId: shared.assignmentId ?? null,
      stepId: shared.stepId ?? null,
      language,
      options,
      payout: shared.payout ?? null,
      run: { combo: 0, misses: 0 },
      paid: new Map(),
      startedAt: new Date().toISOString(),
      keys,
      kanjibase,
      about,
      optionText: new Map(
        questions.map((q) => [q.id, new Map(q.options.map((o) => [o.id, o.text]))]),
      ),
      order: questions.map((q) => q.id),
      answered: new Map(),
      raw: new Map(),
      total: questions.length,
      maxScore,
      completedAt: null,
    },
  };

  return {
    id: sessionId,
    deck_id: parts[0].deck.id,
    deck_title: parts.map(({ deck }) => titleOf(deck, language ?? '')).join(' · '),
    mode: questions[0].mode!,
    answer_type: questions[0].answer_type,
    assignment_id: shared.assignmentId ?? null,
    questions,
    progress: {
      answered: 0,
      correct: 0,
      score: 0,
      max_score: maxScore,
      total: questions.length,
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

  if (key.answerType === 'choice' && !('optionId' in input)) {
    throw new OfflineQuizError('offline.sessionExpired');
  }
  const { deckId, exercise, item } = state.asked.get(questionId)!;
  const { credit, expectedText, diff, readings } = exercise.grade(input, key);
  // Sent as what was shown or typed, not as an id the server never saw.
  const given =
    'optionId' in input ? (state.optionText.get(questionId)?.get(input.optionId) ?? '') : input.text;
  state.raw.set(questionId, {
    vocab_id: key.vocabId,
    item,
    ...(isMixed(state) ? { deck_id: deckId, mode: exercise.key } : {}),
    ...exercise.raw(given),
  });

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
    selected_option_id: 'optionId' in input ? input.optionId : null,
    correct_option_id: key.correctOptionId,
    submitted_text: 'text' in input ? normaliseReading(input.text) : null,
    expected_text: expectedText,
    diff,
    answer_word: key.word ?? null,
    readings,
    item,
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

const isMixed = ({ parts }: LocalState) => parts.length > 1 || parts[0].exercises.length > 1;

const partSent = ({ deck, pool }: SessionPart) => ({
  deck_id: deck.id,
  lesson_keys: pool?.lessonKeys ?? null,
  max_level: pool?.maxLevel ?? null,
  labels: pool?.labels ?? null,
  characters: pool?.characters ?? null,
  readable_to: pool?.readableTo ?? null,
  word_ids: pool?.wordIds ?? null,
});

/**
 * End a session where it is: what was answered counts, and nothing else was
 * asked. Homework is whole or not at all, and has no such end.
 */
export function stopSession(sessionId: string): void {
  if (!current || current.sessionId !== sessionId || current.state.answered.size === 0) return;
  const { state } = current;
  state.order = state.order.filter((id) => state.answered.has(id));
  state.total = state.order.length;
  state.maxScore = state.order.reduce((total, id) => total + (state.keys.get(id)?.points ?? 1), 0);
  state.completedAt ??= new Date().toISOString();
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
    // What the session drew from, so the server re-grades against the same
    // pool — and, for homework, checks it is the part the teacher set. One
    // deck and exercise are named once, several with every answer.
    ...(isMixed(state)
      ? { decks: state.parts.map(partSent) }
      : { ...partSent(state.parts[0]), mode: state.parts[0].exercises[0].mode }),
    assignment_id: state.assignmentId,
    step_id: state.stepId,
    meaning_language: state.language,
    // Only when any is on, so the server grades the same forms the device did.
    ...(Object.keys(state.options).length > 0 ? { options: state.options } : {}),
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
    local_schedule: state.order.flatMap((id): Reviewed[] => {
      const { item, exercise } = state.asked.get(id)!;
      const credit = state.answered.get(id);
      return credit === undefined ? [] : [{ item, skill: exercise.skill, credit }];
    }),
  };
}
