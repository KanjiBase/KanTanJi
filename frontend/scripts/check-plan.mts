/**
 * Checks what a practice put together by hand asks: out of which decks, in
 * which exercises, how many, and what is handed in when it ends or is stopped.
 *
 *   npm run check:plan        # no server needed
 */

import { refOf } from '../src/exercises/items.ts';
import {
  askable, classCovers, clampCount, dealPlan, MAX_SET, mostQuestions, setupToOpen, sourcesOfPlan, toggleExercise, type PlanContext,
} from '../src/lib/practicePlan.ts';
import { partsOf } from '../src/lib/practiceSet.ts';
import type { PracticeSetup } from '../src/lib/preferences.ts';
import type { Schedule } from '../src/lib/schedule.ts';
import type { Picked } from '../src/lib/today.ts';
import type { GradedExercise, Skill } from '../src/exercises/base.ts';
import { buildMixedSession, finishedOperation, gradeOffline, stopSession } from '../src/offline/session.ts';
import type { Classroom, DeckDetail } from '../src/types/index.ts';

let failures = 0;
const same = (actual: unknown, expected: unknown, label: string) => {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  if (!ok) failures += 1;
  console.log(ok ? `  ok    ${label}` : `  FAIL  ${label}: got ${JSON.stringify(actual)}, not ${JSON.stringify(expected)}`);
};

const READINGS = 'あいうえおかきくけこさしすせそたちつてとなにぬねの';
let named = 0;
/** A deck with a lesson for each string, whose kanji each have one word. */
const deckOf = (id: string, ...lessons: string[]): DeckDetail =>
  ({
    id, title: id, kind: 'library', languages: ['en'],
    lessons: lessons.map((kanji, at) => ({ key: `L${at + 1}`, name: `${at + 1}`, kanji: [...kanji] })),
    entries: lessons.flatMap((kanji, at) =>
      [...kanji].map((char) => {
        const reading = READINGS[(named += 1) % READINGS.length];
        return {
          kanji: char, kunyomi: [], onyomi: [], meanings: { en: char }, lesson: `L${at + 1}`,
          vocab: [{
            id: `${id}/${char}`, kb_entity_id: char, surface: char, reading, segments: [{ text: char, ruby: reading }], imi: char,
            meanings: { en: char }, labels: char === '四' ? ['jlpt:N5'] : [], level: 0,
          }],
        };
      }),
    ),
  }) as unknown as DeckDetail;

const DAY = 86_400_000;
const NOW = Date.parse('2026-06-15T12:00:00Z');
const order = deckOf('order', '一二三四', '五六七八', '九十百千');
const own = deckOf('own', '山川花犬');
const decks = [order, own];
const context: PlanContext = { decks, room: null, learning: { order: { deck_id: 'order', start: '五' }, active: null } };
const setup = (fields: Partial<PracticeSetup>): PracticeSetup => ({ exercises: ['card_meaning'], decks: 'active', count: 100, ...fields });
const EMPTY: Schedule = { states: [], last_cards_at: null };
const deal = (given: PracticeSetup, schedule = EMPTY, where = context) => dealPlan(given, where, { schedule, language: 'en', now: NOW });
const words = (picked: Picked[]) => [...new Set(picked.map((one) => refOf(one.item).slice(-1)))].sort().join('');
const sorted = (kanji: string) => [...kanji].sort().join('');

console.log('out of which decks');
{
  same(words(deal(setup({}))), sorted('五六七八'), 'the decks being learned');
  const further = { ...context, learning: { ...context.learning, active: { decks: [{ deck_id: 'order', lesson: 'L3' }] } } };
  same(words(deal(setup({}), EMPTY, further)), sorted('九十百千'), 'whatever they are by then');
  const some = [{ deck_id: 'order', lesson: 'L1' }, { deck_id: 'order', lesson: 'L3' }, { deck_id: 'own', lesson: null }];
  same(words(deal(setup({ decks: some }))), sorted('一二三四九十百千山川花犬'), 'several, or parts of one');
  same(words(deal(setup({ decks: [{ deck_id: 'order', lesson: 'L1' }, { deck_id: 'order', lesson: null }] }))).length, 12, 'the whole of a deck takes in its parts');
  same(deal(setup({ decks: [{ deck_id: 'gone', lesson: null }, { deck_id: 'order', lesson: 'L9' }] })), [], 'what is gone asks nothing, not everything');
  same(words(deal(setup({ decks: some, labels: ['jlpt:N5'] }))), '四', 'only words with the tags chosen');
}

{
  const course = deckOf('course', '一二');
  course.entries[0].vocab[0].level = 2;
  const only = (readable: boolean) => deal(setup({ readable, exercises: ['tango_to_imi'], decks: [{ deck_id: 'course', lesson: null }] }), EMPTY, { ...context, decks: [course] });
  same([words(only(false)), words(only(true))], [sorted('一二'), ''], 'four words are needed to choose from');
  const larger = deckOf('course', '一二三四五');
  larger.entries[0].vocab[0].level = 2;
  const cards = (readable: boolean) => dealPlan(setup({ readable, exercises: ['tango_to_reading'], decks: [{ deck_id: 'course', lesson: null }] }), { ...context, decks: [larger] }, { schedule: EMPTY, language: 'en', now: NOW });
  same([words(cards(false)), words(cards(true))], [sorted('一二三四五'), sorted('二三四五')], 'only words that can be read by then');
}

console.log('by kind of word');
{
  const mine = { ...deckOf('mine', '山川'), kind: 'personal', is_owner: true } as DeckDetail;
  const theirs = { ...deckOf('theirs', '花犬'), kind: 'personal', is_owner: false } as DeckDetail;
  const where = { ...context, decks: [order, mine, theirs] };
  const state = (item: string, stability: number) =>
    ({ item, skill: 'meaning' as Skill, stability, difficulty: 5, reviews: 1, lapses: 0, last_reviewed_at: new Date(NOW - DAY).toISOString() });
  const met: Schedule = { last_cards_at: null, states: [state('word:一', 10), state('word:山', 10), state('word:二', 1)] };
  same(words(deal(setup({ decks: 'mine' }), EMPTY, where)), sorted('山川'), 'all my words: my own decks, not one shared with me');
  same(words(deal(setup({ decks: 'kanjibase' }), EMPTY, where)), sorted('一二三四五六七八九十百千'), 'all KanjiBase words');
  same(words(deal(setup({ decks: 'known' }), met, { ...where, schedule: met })), sorted('一山'), 'words I know: remembered two days or more, from both');
  same(deal(setup({ decks: 'known' }), EMPTY, where), [], 'none known, nothing asked');
}

console.log('in a class');
{
  const study = (fields: object) => ({ deck_id: 'order', title: '', lesson_keys: null, characters: null, available: true, ...fields });
  const at = (...current: object[]) => ({ id: 'c', studies: current, current, deck_ids: [] }) as unknown as Classroom;
  const follow = (...current: object[]) => sourcesOfPlan({ decks: 'class' }, { ...context, room: at(...current) }).map(({ deck, pool }) => [deck.id, pool]);
  same(follow(study({ lesson_keys: ['L2', 'L9'] })), [['order', { lessonKeys: ['L2'] }]], 'the lessons it is at that are still there');
  same(follow(study({ lesson_keys: ['L1'], characters: ['五'] })), [['order', { characters: ['一', '二', '三', '四', '五'] }]], 'by kanji: those, with its lessons\' own');
  same(follow(study({})), [['order', {}]], 'the whole deck');
  const [was, now] = [at(study({ lesson_keys: ['L1'] })), at(study({ lesson_keys: ['L2'] }))];
  const mine = { setup: setup({ decks: [{ deck_id: 'own', lesson: null }], count: 7 }), class_covers: classCovers(was) };
  same(setupToOpen(mine, was).decks, mine.setup.decks, 'the learner\'s own pick stays while the class covers the same');
  same([setupToOpen(mine, now).decks, setupToOpen(mine, now).count], ['class', 7], 'and gives way to the class once it goes on, alone');
  same([setupToOpen(null, now).decks, setupToOpen(null, null).decks], ['class', 'active'], 'nothing chosen yet: what the class is at, or what is being learned');
  same(setupToOpen({ mode: 'imi_to_tango' }, null).exercises, ['imi_to_tango'], 'the exercise an older version remembered');
  same(setupToOpen({ setup: setup({ exercises: ['a_new_game'] }) }, null).exercises, ['tango_to_imi'], 'one this version does not know is left out');
}

console.log('in which exercises, and how many');
{
  const all = setup({ exercises: ['tango_to_reading', 'card_meaning', 'draw_kanji'], decks: [{ deck_id: 'order', lesson: null }] });
  const picked = deal(all);
  same(picked.length, 24, 'each word and kanji once');
  same(mostQuestions(all, askable(all, context, 'en')), 24, 'as many as it said there were');
  same(new Set(picked.map((one) => one.exercise.key)).size, 3, 'by turns in all of them');
  same(picked.every((one) => one.exercise.itemTypes.includes(one.item.type)), true, 'each in one that can ask it');
  const every = { ...all, every: true };
  same([deal(every).length, mostQuestions(every, askable(every, context, 'en'))], [48, 48], 'or each in every one that can');
  same([deal({ ...all, count: 5 }).length, deal({ ...every, count: 30 }).length], [5, 30], 'no more than asked for');
  same([0, 3.4, 999, Number.NaN].map(clampCount), [1, 3, MAX_SET, 1], 'any number up to the limit');
  const known = (item: string, skill: Skill, daysAgo: number) =>
    ({ item, skill, stability: 10, difficulty: 5, reviews: 1, lapses: 0, last_reviewed_at: new Date(NOW - daysAgo * DAY).toISOString() });
  const schedule: Schedule = { last_cards_at: null, states: [...'一二三四'].flatMap((char) => [known(`word:${char}`, 'reading', 1), known(`word:${char}`, 'meaning', 30)]) };
  const two = setup({ exercises: ['tango_to_reading', 'card_meaning'], decks: [{ deck_id: 'order', lesson: 'L1' }] });
  same([...new Set(deal(two, schedule).filter((one) => one.item.type === 'word').map((one) => one.exercise.key))], ['card_meaning'], 'a word where it is known least');
  same(toggleExercise(['card_meaning'], 'draw_kanji'), ['card_meaning', 'draw_kanji'], 'exercises are added');
  same([toggleExercise(['card_meaning', 'draw_kanji'], 'card_meaning'), toggleExercise(['draw_kanji'], 'draw_kanji')], [['draw_kanji'], ['draw_kanji']], 'and taken out, but the last');
}

console.log('a session of several exercises');
{
  const both = setup({ exercises: ['tango_to_imi', 'tango_to_reading'], decks: [{ deck_id: 'order', lesson: null }, { deck_id: 'own', lesson: null }], every: true, count: 20 });
  const play = () => {
    const picked = deal(both) as Picked<GradedExercise>[];
    const session = buildMixedSession(partsOf(picked, decks), 4, { language: 'en', mixed: true });
    return { picked, session };
  };
  const answer = (session: ReturnType<typeof play>['session'], count: number) => {
    for (const question of session.questions.slice(0, count)) {
      gradeOffline(session.id, question.id, question.answer_type === 'choice' ? { optionId: question.options[0].id } : { text: 'あ' });
    }
  };
  const { picked, session } = play();
  const asked = session.questions.map((question) => `${question.mode} ${question.prompt.surface}`).sort();
  same(asked, picked.map((one) => `${one.exercise.key} ${one.item.type === 'word' ? one.item.word.surface : ''}`).sort(), 'asks exactly what was dealt');
  same(session.questions.map((question) => question.index), session.questions.map((_, index) => index), 'numbered as they come');
  answer(session, 20);
  const whole = finishedOperation(session.id) as { decks: { deck_id: string }[]; answers: { mode: string; deck_id: string }[] };
  same([whole.answers.length, new Set(whole.decks.map((deck) => deck.deck_id)).size === whole.decks.length], [20, true], 'is handed in as one, each deck named once');

  const cut = play().session;
  answer(cut, 6);
  same(finishedOperation(cut.id), null, 'is not handed in half done');
  stopSession(cut.id);
  const part = finishedOperation(cut.id) as { answers: unknown[]; local_max_score: number };
  same([part.answers.length, part.local_max_score], [6, 6], 'unless it is stopped: then what was answered counts, and nothing else was asked');
  const none = play().session;
  stopSession(none.id);
  same(finishedOperation(none.id), null, 'stopped before any answer, there is nothing to hand in');
}

console.log(failures ? `\n${failures} FAILED` : '\nplan check: PASS');
process.exitCode = failures ? 1 : 0;
