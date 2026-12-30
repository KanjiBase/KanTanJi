/**
 * The game API on the device itself: no network, no token. Sessions are dealt
 * from the decks the device holds (`lib/queue.ts`, the server's rule),
 * questions are built and graded by the exercises the app practises with, and
 * a finished session goes into the outbox as a `practice.finished` with
 * `game`, which the server grades again, weighs by the options each choice
 * offered, and pays within the day's game bamboo (`SyncService._game`).
 *
 * What it pays here is the estimate the garden shows until the sync; the
 * same rules (`offline/payout.ts` `gamePayout`) make it the same number.
 */

import type { GradedExercise } from '../../exercises/base';
import { refOf, type Item } from '../../exercises/items';
import { EXERCISES } from '../../exercises/registry';
import { weigh } from '../../exercises/shared/evidence';
import { wordLesson } from '../../lib/lessons';
import { meaningOf } from '../../lib/meaning';
import { deal } from '../../lib/queue';
import { isKanji } from '../../offline/kana';
import { wordType, type WordType } from '../../offline/similarity';
import type { ItemState, Reviewed, Schedule } from '../../lib/schedule';
import type { AnswerKey } from '../../offline/generators';
import { gamePayout, payoutRules } from '../../offline/payout';
import type { DeckDetail, GardenRules, GardenState, VocabItem } from '../../types';
import {
  GameApiError,
  type AnswerRequest,
  type AnswerResult,
  type GameApi,
  type GameForm,
  type GameQuestion,
  type GameSkill,
  type Hint,
  type ItemTraits,
  type QuestionRequest,
  type SessionFinished,
  type SessionStart,
  type SessionStarted,
  type WordKind,
} from './types';

const BAMBOO = 'bamboo';
const SESSION_MINUTES = 120;
const QUESTIONS_PER_ITEM = 6;
const ANSWER_TYPE: Record<GameForm, 'choice' | 'text'> = { choice: 'choice', typed: 'text' };
const LEVELS = 5;
/** Decks one session is dealt from, at most (the server's `MAX_DECKS`). */
export const MAX_DECKS = 5;
/** The most a right answer counts for on an item whose word was shown first (the server's `HINTED_COUNTS`). */
const HINTED_COUNTS = 0.5;
const KINDS: Record<WordType, WordKind> = { noun: 'noun', verb: 'verb', i_adjective: 'adjective', na_adjective: 'adjective' };

/** What the device lends the game API; the screen hosting a game fills it in. */
export type LocalEnv = {
  /** `null` for a guest: what they learn stays on the device, and nothing is paid. */
  user: { display_name: string } | null;
  language: string | null;
  decks(): Promise<DeckDetail[]>;
  /** What the learner knows, with practice not yet synced added in. */
  schedule(): Promise<Schedule>;
  rules(): Promise<GardenRules>;
  /** The garden as the device shows it, queued changes included. */
  garden(): Promise<GardenState>;
  /** Bamboo games paid today (UTC), synced and queued. */
  gameBambooToday(now: number): Promise<number>;
  /** Puts a finished session in the outbox (or, for a guest, in the device's memory). */
  handIn(fields: Record<string, unknown>): Promise<void>;
  now?: () => number;
  random?: () => number;
};

type Dealt = {
  item: string;
  standing: SessionStarted['items'][number]['standing'];
  deckId: string;
  word: VocabItem;
  traits: ItemTraits;
};
type Asked = {
  item: string;
  deckId: string;
  word: VocabItem;
  exercise: GradedExercise;
  form: GameForm;
  key: AnswerKey;
  optionText: Map<string, string>;
  options: number;
  result?: AnswerResult & { raw: Record<string, unknown>; flat: boolean };
};
type Session = {
  id: string;
  request: SessionStart & { skills: GameSkill[]; forms: GameForm[] };
  startedAt: number;
  expiresAt: number;
  items: Dealt[];
  asked: Map<string, Asked>;
  order: string[];
  /** Items whose word was shown before it was asked. */
  hints: Set<string>;
  finished?: SessionFinished;
};

/** The exercise that asks this skill in this form, as each declares (the server's `exercise_for`). */
export function exerciseFor(skill: GameSkill, form: GameForm): GradedExercise | undefined {
  return EXERCISES.find(
    (one): one is GradedExercise =>
      !one.selfGraded && one.skill === skill && one.answerType === ANSWER_TYPE[form] && one.itemTypes.includes('word'),
  );
}

/** Where a word comes among new ones: lesson, then where it is taught; `null` when it may not be new. */
function newOrder(deck: DeckDetail, word: VocabItem, place: number): number | undefined {
  if ((word.level ?? 0) > 1) return undefined;
  const lessons = new Map((deck.lessons ?? []).map((lesson, index) => [lesson.key, index]));
  const entry = deck.entries.find((one) => one.vocab.some((vocab) => vocab.id === word.id));
  const lesson = entry ? wordLesson(entry, word) : null;
  return ((lesson != null ? lessons.get(lesson) : undefined) ?? lessons.size) * 100_000 + place;
}

/**
 * A word's level, 1–5: its lesson's place among the deck's lessons, or, in no
 * lesson, its own place among the deck's words (the server's `course_levels`).
 */
export function courseLevel(deck: DeckDetail): (word: VocabItem) => number {
  const lessons = new Map((deck.lessons ?? []).map((lesson, index) => [lesson.key, index]));
  const words = deck.entries.flatMap((entry) => entry.vocab.map((word) => ({ word, entry })));
  const places = new Map(words.map(({ word }, place) => [word.id, place]));
  const lessonOf = new Map(words.map(({ word, entry }) => [word.id, wordLesson(entry, word)]));
  return (word) => {
    const lesson = lessonOf.get(word.id);
    const inLesson = lesson != null ? lessons.get(lesson) : undefined;
    const [place, count] =
      inLesson !== undefined ? [inLesson, lessons.size] : [places.get(word.id) ?? 0, Math.max(1, places.size)];
    return 1 + Math.floor((place * LEVELS) / count);
  };
}

/**
 * The decks a session that names none is dealt from (the server's
 * `decks_to_deal`): those practised most recently first, then the rest in the
 * order listed, `MAX_DECKS` at most; equal times keep the listed order.
 */
export function decksToDeal(listed: string[], lastPractised: Map<string, number>): string[] {
  const practised = listed
    .filter((deck) => lastPractised.has(deck))
    .sort((a, b) => lastPractised.get(b)! - lastPractised.get(a)!);
  return [...practised, ...listed.filter((deck) => !lastPractised.has(deck))].slice(0, MAX_DECKS);
}

/**
 * When each deck was last practised, as the device can tell: the latest review
 * of any of its words. The server goes by the answers recorded in each deck,
 * so a word shared by two decks makes both recent here.
 */
export function lastPractised(decks: DeckDetail[], states: ItemState[]): Map<string, number> {
  const reviewed = new Map<string, number>();
  for (const state of states) {
    const at = Date.parse(state.last_reviewed_at);
    if (at > (reviewed.get(state.item) ?? -Infinity)) reviewed.set(state.item, at);
  }
  const found = new Map<string, number>();
  for (const deck of decks) {
    for (const word of deck.entries.flatMap((entry) => entry.vocab)) {
      const at = reviewed.get(refOf({ type: 'word', id: word.id, word } as Item));
      if (at !== undefined && at > (found.get(deck.id) ?? -Infinity)) found.set(deck.id, at);
    }
  }
  return found;
}

/** The kanji of a word, each once, in order. */
export function kanjiOf(word: Pick<VocabItem, 'surface'>): string[] {
  return [...new Set(Array.from(word.surface))].filter(isKanji);
}

/** An opaque id for each kanji, unique within the session. */
export function familyIds(characters: Iterable<string>, random: () => number): Map<string, string> {
  const ids = new Map<string, string>();
  const taken = new Set<string>();
  const draw = () => `f${Math.floor(random() * 0x100000000).toString(16).padStart(8, '0')}`;
  for (const char of characters) {
    if (ids.has(char)) continue;
    let id = draw();
    while (taken.has(id)) id = draw();
    ids.set(char, id);
    taken.add(id);
  }
  return ids;
}

export function localGameApi(env: LocalEnv): GameApi {
  const now = env.now ?? Date.now;
  const random = env.random ?? Math.random;
  const sessions = new Map<string, Session>();
  let counter = 0;

  const open = (id: string): Session => {
    const session = sessions.get(id);
    if (!session) throw new GameApiError('There is no such session.', 404);
    if (session.finished) throw new GameApiError('This session is finished.', 409);
    if (session.expiresAt <= now()) throw new GameApiError('This session has expired.', 410);
    return session;
  };
  const deckOf = async (deckId: string): Promise<DeckDetail> => {
    const found = (await env.decks()).find((deck) => deck.id === deckId);
    if (!found) throw new GameApiError('A deck of this session is no longer on this device.', 409);
    return found;
  };
  const pool = (session: Session) => ({ lessonKeys: session.request.lesson_keys ?? null, language: env.language });

  return {
    async me() {
      return { display_name: env.user?.display_name ?? '', scopes: ['practice', 'progress:read'], app: null };
    },

    async currencies() {
      const rules = await env.rules();
      return [{ id: BAMBOO, name: 'Bamboo', daily_limit: rules.game_bamboo_per_day ?? 0, sellable: false }];
    },

    async wallet() {
      return [{ currency: BAMBOO, amount: env.user ? (await env.garden()).bamboo : 0 }];
    },

    async decks() {
      return (await env.decks()).map((deck) => ({ id: deck.id, title: deck.title }));
    },

    async start(request) {
      const skills: GameSkill[] = [...new Set<GameSkill>(request.skills ?? ['meaning'])];
      const forms: GameForm[] = [...new Set<GameForm>(request.forms ?? ['choice'])];
      const exercises = skills.flatMap((skill) => forms.map((form) => exerciseFor(skill, form))).filter(
        (exercise): exercise is GradedExercise => exercise !== undefined,
      );
      if (!exercises.length) throw new GameApiError('No exercise asks that skill in that form.', 422);

      const held = await env.decks();
      const { states } = await env.schedule();
      const deckIds =
        request.deck_ids ?? decksToDeal(held.map((deck) => deck.id), lastPractised(held, states));
      const candidates: { item: string; newOrder?: number }[] = [];
      const where = new Map<string, { deckId: string; word: VocabItem; level: number }>();
      for (const deckId of new Set(deckIds)) {
        const deck = held.find((one) => one.id === deckId);
        if (!deck) throw new GameApiError('There is no such deck on this device.', 404);
        const words = new Map<string, VocabItem>();
        for (const exercise of exercises) {
          for (const word of exercise.pool(deck, { lessonKeys: request.lesson_keys ?? null, language: env.language })) {
            if (!words.has(word.id)) words.set(word.id, word);
          }
        }
        const places = new Map(deck.entries.flatMap((entry) => entry.vocab).map((word, place) => [word.id, place]));
        const level = courseLevel(deck);
        for (const word of words.values()) {
          const item = refOf({ type: 'word', id: word.id, word } as Item);
          if (where.has(item)) continue;
          where.set(item, { deckId: deck.id, word, level: level(word) });
          candidates.push({ item, newOrder: newOrder(deck, word, places.get(word.id) ?? 0) });
        }
      }
      if (!candidates.length) throw new GameApiError('These decks have nothing to ask that way.', 422);

      const at = now();
      const dealt = deal(candidates, states, {
        skills,
        size: Math.max(1, Math.min(30, request.size ?? 10)),
        now: at,
        utcOffsetMinutes: 0,
        mix: request.mix ?? 'mixed',
      });
      const families = familyIds(
        dealt.flatMap((one) => kanjiOf(where.get(one.item)!.word)),
        random,
      );
      counter += 1;
      const id = `local-${at.toString(36)}-${counter}`;
      const session: Session = {
        id,
        request: { ...request, skills, forms },
        startedAt: at,
        expiresAt: at + SESSION_MINUTES * 60_000,
        items: dealt.map((one) => {
          const { deckId, word, level } = where.get(one.item)!;
          const traits: ItemTraits = {
            kind: KINDS[wordType(word)],
            level,
            families: kanjiOf(word).map((char) => families.get(char)!),
          };
          return { item: one.item, standing: one.standing, deckId, word, traits };
        }),
        asked: new Map(),
        order: [],
        hints: new Set(),
      };
      sessions.set(id, session);
      return {
        session_id: id,
        expires_at: new Date(session.expiresAt).toISOString(),
        items: session.items.map(({ item, standing, traits }) => ({ item, standing, traits })),
      };
    },

    async hint(sessionId: string, item: string): Promise<Hint> {
      const session = open(sessionId);
      const dealt = session.items.find((one) => one.item === item);
      if (!dealt) throw new GameApiError('That item is not in this session.', 422);
      if (dealt.standing !== 'new') throw new GameApiError('Only a new word can be shown before it is asked.', 422);
      session.hints.add(item);
      return {
        item,
        surface: dealt.word.surface,
        reading: dealt.word.reading,
        meaning: meaningOf(dealt.word, env.language),
      };
    },

    async ask(sessionId: string, request: QuestionRequest): Promise<GameQuestion> {
      const session = open(sessionId);
      if (!session.request.skills.includes(request.skill) || !session.request.forms.includes(request.form)) {
        throw new GameApiError('This session was not started for that skill or form.', 422);
      }
      const dealt = session.items.find((one) => one.item === request.item);
      if (!dealt) throw new GameApiError('That item is not in this session.', 422);
      if (session.asked.size >= QUESTIONS_PER_ITEM * session.items.length) {
        throw new GameApiError('This session has asked all it may. Finish it and start another.', 429);
      }
      const exercise = exerciseFor(request.skill, request.form);
      if (!exercise) throw new GameApiError('No exercise asks that skill in that form.', 422);
      const deck = await deckOf(dealt.deckId);
      const built = exercise.build({
        deck,
        pool: { ...pool(session), first: [dealt.word.id] },
        questionCount: 1,
        choiceCount: Math.max(2, Math.min(8, request.options ?? 4)),
        options: {},
      });
      const question = built.questions.find((one) => built.keys.get(one.id)?.vocabId === dealt.word.id);
      if (!question) throw new GameApiError('That item cannot be asked that way.', 422);
      session.asked.set(question.id, {
        item: dealt.item,
        deckId: dealt.deckId,
        word: dealt.word,
        exercise,
        form: request.form,
        key: built.keys.get(question.id)!,
        optionText: new Map(question.options.map((option) => [option.id, option.text])),
        options: question.options.length,
      });
      session.order.push(question.id);
      return {
        question_id: question.id,
        item: dealt.item,
        skill: request.skill,
        form: request.form,
        prompt: question.prompt,
        options: question.options.map(({ id, text }) => ({ id, text })),
        typed_input: question.typed_input ?? 'kana',
      };
    },

    async answer(sessionId: string, request: AnswerRequest): Promise<AnswerResult> {
      const session = open(sessionId);
      const asked = session.asked.get(request.question_id);
      if (!asked) throw new GameApiError('There is no such question in this session.', 404);
      if (!asked.result) {
        let given: string;
        let graded;
        if (asked.form === 'choice') {
          const text = request.option_id ? asked.optionText.get(request.option_id) : undefined;
          if (text === undefined) throw new GameApiError('Pick one of the question\'s options.', 422);
          given = text;
          graded = asked.exercise.grade({ optionId: request.option_id! }, asked.key);
        } else {
          given = (request.text ?? '').trim();
          graded = asked.exercise.grade({ text: given }, asked.key);
        }
        const evidence = weigh(asked.form, graded.credit, asked.form === 'choice' ? asked.options : 0);
        const hinted = session.hints.has(asked.item);
        asked.result = {
          question_id: request.question_id,
          credit: graded.credit,
          counts: hinted ? Math.min(evidence.counts, HINTED_COUNTS) : evidence.counts,
          moves_schedule: evidence.schedules,
          flat: evidence.selfGraded,
          solution: {
            surface: asked.word.surface,
            reading: asked.word.reading,
            meaning: meaningOf(asked.word, env.language),
            correct_option_id: asked.key.correctOptionId,
          },
          raw: {
            vocab_id: asked.word.id,
            item: asked.item,
            deck_id: asked.deckId,
            mode: asked.exercise.key,
            ...asked.exercise.raw(given),
            ...(asked.form === 'choice' ? { options: asked.options } : {}),
            ...(hinted ? { hinted: true } : {}),
          },
        };
      }
      const { raw: _raw, flat: _flat, ...result } = asked.result;
      return result;
    },

    async finish(sessionId: string): Promise<SessionFinished> {
      const session = sessions.get(sessionId);
      if (!session) throw new GameApiError('There is no such session.', 404);
      if (session.finished) return session.finished;
      if (session.expiresAt <= now()) throw new GameApiError('This session has expired, so it cannot be finished.', 410);
      const answered = session.order.map((id) => session.asked.get(id)!).filter((one) => one.result);
      const at = now();

      let paid = 0;
      let capped = false;
      if (answered.length) {
        const rules = await env.rules();
        if (env.user) {
          ({ paid, capped } = gamePayout(
            answered.map((one) => [one.result!.counts, one.result!.flat] as const),
            payoutRules(rules),
            { flat: rules.card_bamboo, before: await env.gameBambooToday(at), perDay: rules.game_bamboo_per_day ?? 0 },
          ));
        }
        const reviewed: Reviewed[] = answered
          .filter((one) => one.result!.moves_schedule)
          .map((one) => ({ item: one.item, skill: one.exercise.skill, credit: one.result!.counts }));
        const decks = [...new Set(answered.map((one) => one.deckId))];
        await env.handIn({
          game: session.request.app ?? 'kantanji',
          decks: decks.map((deckId) => ({ deck_id: deckId, lesson_keys: session.request.lesson_keys ?? null })),
          meaning_language: env.language,
          started_at: new Date(session.startedAt).toISOString(),
          completed_at: new Date(at).toISOString(),
          utc_offset_minutes: -new Date(at).getTimezoneOffset(),
          answers: answered.map((one) => one.result!.raw),
          local_bamboo: paid,
          local_game_bamboo: paid,
          local_schedule: reviewed,
        });
      }
      session.finished = {
        rewards: [{ currency: BAMBOO, amount: paid }],
        balances: [{ currency: BAMBOO, amount: env.user ? (await env.garden()).bamboo : 0 }],
        capped,
        progress: [],
      };
      return session.finished;
    },
  };
}

/** Bamboo games paid on the UTC day of `now`: what the server counted, and what waits to sync. */
export function gameBambooOn(
  garden: Pick<GardenState, 'streak_days'>,
  queued: readonly { kind: string; completed_at?: unknown; local_game_bamboo?: unknown; game?: unknown }[],
  now: number,
): number {
  const day = new Date(now).toISOString().slice(0, 10);
  const synced = (garden.streak_days ?? []).find((one) => one.day === day)?.game_bamboo ?? 0;
  const waiting = queued
    .filter((op) => op.kind === 'practice.finished' && op.game && String(op.completed_at ?? '').slice(0, 10) === day)
    .reduce((total, op) => total + Number(op.local_game_bamboo ?? 0), 0);
  return synced + waiting;
}
