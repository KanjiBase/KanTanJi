/**
 * Checks the schedule on the device: that an answer does to it what the
 * server's does (`data/schedule-fixtures.json`, also checked by
 * `backend/tests/kantanji/test_schedule.py`).
 *
 *   npm run check:schedule        # no server needed
 */

import { readFileSync } from 'node:fs';

import { refOf } from '../src/exercises/items.ts';
import { CARDS, exercisesFor } from '../src/exercises/registry.ts';
import { nextHomework } from '../src/lib/homework.ts';
import { knownKanji } from '../src/lib/script.ts';
import { doneToday, drawSet, itemsSet, newSet, refsIn, reviewDone, sourcesOf, todaySet, trickySet, withOutlines, type Deal, type Picked } from '../src/lib/today.ts';
import { itemLevels, levelCounts } from '../src/lib/memory.ts';
import { partsOf } from '../src/lib/practiceSet.ts';
import { buildMixedSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
import type { GradedExercise } from '../src/exercises/base.ts';
import { EMPTY_SCHEDULE, withPractice, type Schedule } from '../src/lib/schedule.ts';
import type { FlashCard } from '../src/offline/cards.ts';
import { interval, ratingOf, retrievability, review, type Memory, type Rating } from '../src/offline/fsrs.ts';
import type { Assignment, Classroom, DeckDetail } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type Step = {
  rating: Rating;
  after_days: number;
  retrievability: number | null;
  stability: number;
  difficulty: number;
  interval: number;
};
const fixtures = JSON.parse(
  readFileSync(new URL('../../data/schedule-fixtures.json', import.meta.url), 'utf8'),
) as { cases: { name: string; reviews: Step[] }[] };
const near = (a: number, b: number) => Math.abs(a - b) <= 1e-6 * Math.max(1, Math.abs(b));

console.log('shared fixtures');
for (const { name, reviews } of fixtures.cases) {
  let memory: Memory | null = null;
  let ok = true;
  for (const step of reviews) {
    if (memory) ok &&= near(retrievability(memory, step.after_days), step.retrievability!);
    memory = review(memory, step.rating, step.after_days);
    ok &&= near(memory.stability, step.stability) && near(memory.difficulty, step.difficulty);
    ok &&= interval(memory) === step.interval;
  }
  check(ok, name);
}
check([0, 0.5, 1].map(ratingOf).join() === 'again,hard,good', 'credit is a rating');

console.log('practice still on the device');
const START = Date.parse('2026-01-01T08:00:00Z');
const op = (day: number, credits: Record<string, number>, cards = false) => ({
  op_id: `${day}`,
  kind: 'practice.finished',
  created_at: '',
  completed_at: new Date(START + day * 86_400_000).toISOString(),
  local_cards: cards,
  local_schedule: Object.entries(credits).map(([item, credit]) => ({ item, skill: 'reading' as const, credit })),
});
{
  const all = [op(0, { a: 1, b: 1 }), op(3, { a: 1, b: 0 }), op(15, { a: 0.5 }, true)];
  const whole = withPractice(EMPTY_SCHEDULE, all);
  const byItem = new Map(whole.states.map((state) => [state.item, state]));
  let expected: Memory | null = null;
  for (const [rating, days] of [['good', 0], ['good', 3], ['hard', 12]] as const) expected = review(expected, rating, days);
  check(near(byItem.get('a')!.stability, expected!.stability), 'answers are taken in one after another');
  check(byItem.get('b')!.lapses === 1 && byItem.get('a')!.lapses === 0, 'forgetting something known is a lapse');
  check(whole.last_cards_at === all[2].completed_at, 'the last cards are those rated, not other exercises');
  const inTwo = withPractice(withPractice(EMPTY_SCHEDULE, all.slice(0, 1)), all.slice(1));
  check(JSON.stringify(inTwo) === JSON.stringify(whole), 'a part of them synced meanwhile makes no difference');
  check(JSON.stringify(withPractice(whole, all.slice(2))) === JSON.stringify(whole), 'practice already in the copy is not counted twice');
  const old = { op_id: 'x', kind: 'practice.finished', created_at: '', completed_at: all[0].completed_at };
  check(withPractice(EMPTY_SCHEDULE, [old]).states.length === 0, 'practice queued by an earlier version is waited for');
}

console.log('the set of today');
const NOW = Date.parse('2026-06-15T12:00:00Z');
const DAY = 86_400_000;
type Word = { surface: string; level?: number; reading?: string };
/** A deck whose every lesson teaches kanji with words; a kanji means itself. */
function deckOf(id: string, lessons: { kanji: string; words: Word[] }[][]): DeckDetail {
  return {
    id,
    languages: ['en'],
    lessons: lessons.map((_, index) => ({ key: `L${index + 1}`, name: '', kanji: [] })),
    entries: lessons.flatMap((entries, index) =>
      entries.map(({ kanji, words }) => ({
        kanji, kunyomi: [], onyomi: [], meanings: { en: kanji }, lesson: `L${index + 1}`,
        vocab: words.map(({ surface, level = 0, reading = surface }) => ({
          id: surface, deck_id: id, kanji, tango_raw: surface, surface, reading, segments: [],
          imi: surface, meanings: { en: surface }, library: true, level,
        })),
      })),
    ),
  } as unknown as DeckDetail;
}
type Known = { item: string; skill?: 'meaning' | 'reading' | 'recall' | 'writing'; daysAgo: number; stability?: number; difficulty?: number; lapses?: number };
const scheduleOf = (known: Known[]): Schedule => ({
  last_cards_at: null,
  states: known.map(({ item, skill = 'meaning', daysAgo, stability = 1, difficulty = 5, lapses = 0 }) => ({
    item, skill, stability, difficulty, lapses, reviews: 1, last_reviewed_at: new Date(NOW - daysAgo * DAY).toISOString(),
  })),
});
const deal = (deck: DeckDetail, known: Known[], more: Partial<Deal> = {}): Deal => ({
  sources: [{ deck, introduces: true }], schedule: scheduleOf(known), language: 'en', size: 10, now: NOW, utcOffsetMinutes: 0, ...more,
});
const refs = (cards: Picked[]) => cards.map((card) => refOf(card.item));
const list = (cards: Picked[]) => refs(cards).join(' ');

const many = Array.from({ length: 600 }, (_, index) => ({ surface: `w${index}` }));
const big = deckOf('big', [[{ kanji: '山', words: many }]]);
{
  const pile = many.slice(0, 500).map(({ surface }, index) => ({ item: `word:${surface}`, daysAgo: 60, stability: 1 + index / 10 }));
  const set = todaySet(deal(big, pile));
  const isNew = refs(set).filter((ref) => !pile.some((one) => one.item === ref));
  check(set.length === 10 && isNew.length === 0, `500 waiting after 60 days away are still 10 cards, none new (${set.length}, ${isNew.length})`);
  check(Array.isArray(set) && Object.keys(set).length === 10, 'and nothing says how many were left out');
  check(refs(set)[0] === 'word:w499', 'the best remembered comes first');
  check(refs(set).includes('word:w0'), 'the most faded has a place too');
  const few = todaySet(deal(big, pile.slice(0, 4)));
  check(few.length === 7, `with room there are new ones, at most 3 in 10 (${few.length})`);
}
{
  const day = todaySet(deal(big, [{ item: 'word:w1', daysAgo: 0.01 }]));
  check(!refs(day).includes('word:w1'), 'what was answered today waits for another day');
  check(day.length === 5, `a beginner's set is enough for the day to count (${day.length})`);
  const learnt = many.map(({ surface }, index) => ({ item: `word:${surface}`, daysAgo: 1, stability: 50 + index }));
  learnt.push({ item: 'kanji:山', daysAgo: 1, stability: 9000 });
  const ahead = todaySet(deal(big, [...learnt, ...learnt.map((one) => ({ ...one, skill: 'recall' as const }))]));
  check(ahead.length === 5 && refs(ahead)[0] === 'word:w0', 'with nothing waiting, the next in line fill it');
}
{
  const course = deckOf('course', [
    [{ kanji: '一', words: [{ surface: '一' }, { surface: '一二', level: 1 }, { surface: '一人', level: 2 }] }, { kanji: '二', words: [{ surface: '二' }] }],
    [{ kanji: '人', words: [{ surface: '人' }] }],
  ]);
  check(list(newSet(deal(course, [], { size: 5 }))) === 'kanji:一 word:一 kanji:二 word:二 word:一二', `new: lesson by lesson, a kanji before its words, later kanji not yet (${list(newSet(deal(course, [], { size: 5 })))})`);
  const second = deal(course, []);
  second.sources[0].startWith = ['L2'];
  check(list(newSet(second)).startsWith('kanji:人 word:人 kanji:一'), 'the lessons being practised come first');
  second.sources[0].introduces = false;
  check(newSet(second).length === 0 && todaySet(second).length === 0, 'a deck may be only for what is known already');
  const recallOf = (stability: number) =>
    todaySet(deal(course, [{ item: 'word:一', daysAgo: 1, stability }])).some((card) => card.exercise.skill === 'recall');
  check(!recallOf(6) && recallOf(7), 'the word is asked for once its meaning holds for a week');
  const both = todaySet(deal(course, [{ item: 'word:一', daysAgo: 9 }, { item: 'word:一', skill: 'recall', daysAgo: 9 }]));
  check(refs(both).filter((ref) => ref === 'word:一').length === 1, 'one card about a word in a set');
  const copy = { ...course, id: 'copy' };
  const twice = todaySet({ ...deal(course, []), sources: [{ deck: course, introduces: true }, { deck: copy, introduces: true }] });
  check(new Set(refs(twice)).size === twice.length, 'nor two from two decks');
  const tricky = trickySet(deal(course, [
    { item: 'word:一', daysAgo: 1, difficulty: 8 }, { item: 'word:二', daysAgo: 1, difficulty: 9.5, lapses: 2 }, { item: 'word:人', daysAgo: 1, difficulty: 4 },
  ]));
  check(list(tricky) === 'word:二 word:一', 'tricky: the hardest first, and only those');
}
{
  const at = (iso: string | null) => ({ states: [], last_cards_at: iso });
  check(doneToday(at('2026-06-15T01:00:00Z'), NOW, 0) && !doneToday(at('2026-06-15T01:00:00Z'), NOW, -120), 'done today, by the clock of the learner');
  check(!doneToday(at(null), NOW, 0), 'not done before the first set');
}

console.log('sets in any exercise');
{
  const typed = exercisesFor('tango_to_reading');
  const course = deckOf('course', [
    [{ kanji: '一', words: [{ surface: '一' }] }, { kanji: '二', words: [{ surface: '二' }] }],
    [{ kanji: '人', words: [{ surface: '人' }, { surface: '一人' }] }],
  ].map((lesson) => lesson.map((entry) => ({ ...entry, words: entry.words.map((word) => ({ ...word, reading: 'ひと' })) }))));
  check(exercisesFor(null) === CARDS && exercisesFor('newer_than_this_app') === CARDS, 'without a known exercise, cards');
  const pile = many.slice(0, 500).map(({ surface }, index) => ({ item: `word:${surface}`, daysAgo: 60, stability: 1 + index / 10 }));
  check(todaySet(deal(big, pile), exercisesFor('tango_to_imi')).length === 10, 'a graded set is as small as one of cards');
  const known = deal(course, [
    { item: 'word:二', skill: 'reading', daysAgo: 9 }, { item: 'word:人', daysAgo: 1, stability: 2 }, { item: 'word:一人', daysAgo: 1, stability: 9 },
  ]);
  const set = todaySet(known, typed);
  check(list(set) === 'word:二 word:一人 word:人 word:一', `typed: what waits, what holds, what was met, what is new (${list(set)})`);
  check(set.every((one) => one.exercise.key === 'tango_to_reading'), 'all in the exercise chosen');
  known.sources[0].introduces = false;
  check(!refs(todaySet(known, typed)).includes('word:一'), 'nothing new out of a deck that brings nothing new');
  const slipping = deal(course, [{ item: 'word:二', skill: 'reading', daysAgo: 2, lapses: 1 }, { item: 'word:一', daysAgo: 2, lapses: 1 }]);
  check(list(trickySet(slipping, typed)) === 'word:二', 'tricky in this exercise, not in another');

  const answered = (count: number, skill: 'reading' | 'meaning') =>
    scheduleOf(many.slice(0, count).map(({ surface }) => ({ item: `word:${surface}`, skill, daysAgo: 0.01 })));
  check(!reviewDone(typed, answered(4, 'reading'), NOW, 0) && reviewDone(typed, answered(5, 'reading'), NOW, 0), 'done after as many as make a day');
  check(!reviewDone(typed, answered(5, 'meaning'), NOW, 0) && !reviewDone(CARDS, answered(5, 'meaning'), NOW, 0), 'another skill is not it, nor are cards done without cards');

  const library = (states: Known[], size = 10) => ({ decks: [course, { ...course, id: 'copy' }], schedule: scheduleOf(states), language: 'en', size, now: NOW, utcOffsetMinutes: 0 });
  const some = ['kanji:人', 'word:一', 'word:gone'];
  check(list(itemsSet(some, CARDS, library([]))) === 'kanji:人 word:一', 'chosen items as cards; one of a deck not here is left out');
  check(list(itemsSet(['kanji:人'], typed, library([{ item: 'word:人', skill: 'reading', daysAgo: 1 }]))) === 'word:一人', 'a kanji typed is its word least known');
  check(list(itemsSet(['word:一人'], exercisesFor('draw_kanji'), library([]))) === 'kanji:一', 'a word drawn is one of its kanji');
  const order = itemsSet(['word:一', 'word:二', 'word:人'], typed, library([
    { item: 'word:一', skill: 'reading', daysAgo: 0.01 }, { item: 'word:二', skill: 'reading', daysAgo: 5 },
  ]));
  check(list(order) === 'word:人 word:二 word:一', 'the least known first, today\'s last');
  check(itemsSet(['word:一', 'word:二', 'word:人'], typed, library([], 2)).length === 2, 'no more than asked for');

  const other = deckOf('other', [[{ kanji: '山', words: [{ surface: '山' }, { surface: '川' }, { surface: '火' }, { surface: '水' }] }]]);
  const decks = [big, other];
  const picked = itemsSet(['word:w3', 'word:山', 'word:w5'], exercisesFor('tango_to_imi'), { ...library([]), decks }) as Picked<GradedExercise>[];
  const parts = partsOf(picked, decks);
  const session = buildMixedSession(parts, 4, { language: 'en' });
  check(parts.length === 2 && new Set(parts.map((part) => part.deck.id)).size === 2, 'a part per deck');
  check(session.questions.map((one) => one.prompt.surface).sort().join() === 'w3,w5,山', 'exactly what was picked is asked');
  check(session.questions.every((one) => one.options.length === 4), 'wrong options come from the whole deck');
  for (const one of session.questions) gradeOffline(session.id, one.id, { optionId: one.options[0].id });
  const sent = finishedOperation(session.id) as { decks: { word_ids: unknown }[]; answers: { deck_id: string; mode: string }[] };
  check(sent.decks.length === 2 && sent.decks.every((one) => one.word_ids === null) && sent.answers.every((one) => one.deck_id && one.mode === 'tango_to_imi'), 'sent as whole decks, each answer naming its own');
}

console.log('what is known, and how firmly');
{
  const course = deckOf('course', [['一', '二', '三', '四', '五', '六'].map((kanji) => ({ kanji, words: [{ surface: kanji }] }))]);
  const states: Known[] = [
    { item: 'word:一', daysAgo: 1, stability: 1.9 }, { item: 'word:二', daysAgo: 1, stability: 2 }, { item: 'word:三', daysAgo: 1, stability: 7 },
    { item: 'kanji:四', daysAgo: 1, stability: 21 }, { item: 'word:五', daysAgo: 1, stability: 90 },
    { item: 'word:一', skill: 'reading', daysAgo: 1, stability: 30 }, { item: 'word:elsewhere', daysAgo: 1, stability: 30 },
  ];
  const among = refsIn(deal(course, []));
  const counts = (known: Known[], skill?: 'meaning' | 'reading') => levelCounts(itemLevels(scheduleOf(known), among, skill)).join();
  check(counts(states) === '0,1,1,2,1', `each item once, where it is known best, and only of what is studied (${counts(states)})`);
  check(counts(states, 'meaning') === '1,1,1,1,1' && counts(states, 'reading') === '0,0,0,1,0', 'or one skill alone');
  check(counts(states.map((one) => ({ ...one, daysAgo: 400 }))) === counts(states), 'a year away shrinks nothing');
}

console.log('kanji to draw');
{
  const course = deckOf('course', [['一', '二', '三', '四', '五', '六'].map((kanji) => ({ kanji, words: [{ surface: kanji }] }))]);
  const drawn = (kanji: string, daysAgo: number, stability = 1): Known => ({ item: `kanji:${kanji}`, skill: 'writing', daysAgo, stability });
  const five = { size: 5 };
  check(list(drawSet(deal(course, [], five))) === 'kanji:一 kanji:二 kanji:三 kanji:四 kanji:五', 'kanji only, in the order they are taught');
  const later = drawSet(deal(course, [drawn('三', 9), drawn('一', 0.01), drawn('二', 1, 50), drawn('五', 30)], five));
  check(list(later) === 'kanji:三 kanji:五 kanji:四 kanji:六 kanji:二', `those that wait first, none twice in a day (${list(later)})`);
  const known = deal(course, [{ item: 'kanji:二', daysAgo: 3 }], five);
  known.sources[0].introduces = false;
  check(list(drawSet(known)) === 'kanji:二', 'out of a deck that brings nothing new, what is known');
  const outlines = withOutlines(drawSet(deal(course, [drawn('一', 9, 7), drawn('二', 9, 6)], five)), scheduleOf([drawn('一', 9, 7), drawn('二', 9, 6)]));
  check(outlines.every((card) => card.outline === (card.item.id !== '一')), 'over its outline, until writing it holds for a week');
  const meant = (kanji: string, stability: number): Known => ({ item: `kanji:${kanji}`, skill: 'meaning', daysAgo: 1, stability });
  const states = [meant('一', 30), meant('二', 30), drawn('二', 1, 0.4), meant('三', 3), meant('四', 30), drawn('四', 1, 3)];
  const memory = withOutlines(drawSet(deal(course, states, five)), scheduleOf(states));
  const outlined = memory.filter((card) => card.outline).map((card) => card.item.id).join('');
  check(
    memory.some((card) => card.item.id === '一') && memory.every((card) => card.outline === !['一', '四'].includes(card.item.id)),
    `a kanji known well otherwise is drawn from memory, unless its drawing slipped (${outlined})`,
  );
  check([...todaySet(deal(course, [drawn('一', 9)])), ...trickySet(deal(course, [{ ...drawn('一', 9), lapses: 3 }]))].every((card) => !card.exercise.drawn), 'today never asks to draw');
}

console.log('where cards come from');
{
  const one = deckOf('one', [[{ kanji: '一', words: [{ surface: '一' }] }], [{ kanji: '二', words: [{ surface: '二' }] }], [{ kanji: '三', words: [{ surface: '三' }] }]]);
  const two = deckOf('two', [[{ kanji: '山', words: [{ surface: '山' }] }]]);
  const study = (deck_id: string, lesson_keys: string[] | null, characters: string[] | null = null) => ({ deck_id, title: '', lesson_keys, characters, available: true });
  const room = { studies: [study('one', ['L1', 'L2'])], current: [study('one', ['L2'])], deck_ids: ['one', 'two'] } as unknown as Classroom;
  const from = (sources: Deal['sources']) => list(newSet({ ...deal(one, []), sources }));
  check(from(sourcesOf(room, [one, two], null)) === 'kanji:二 word:二 kanji:一 word:一', 'in a class: what it has opened, from where it is now');
  const byKanji = { ...room, current: [], studies: [study('one', ['L1'], ['三'])] } as unknown as Classroom;
  check(from(sourcesOf(byKanji, [one, two], null)) === 'kanji:一 word:一 kanji:三 word:三', 'its lessons, and the kanji it covers besides');
  const listed = { ...room, deck_ids: ['one'] } as unknown as Classroom;
  const under = { ...deal(one, [{ item: 'word:山', daysAgo: 9 }]), sources: sourcesOf(listed, [one, { ...two, is_owner: true }], { deck_ids: ['two'] }) };
  check(refs(todaySet(under)).includes('word:山'), 'an own deck under the class brings back what is known in it');
  check(!list(newSet({ ...under, schedule: deal(one, []).schedule })).includes('山'), 'but no new cards');
  const started = {
    ...room, public: true, current: [study('one', ['L3'])],
    studies: [study('one', ['L3']), { ...study('one', ['L1', 'L2']), before_start: true }],
  } as unknown as Classroom;
  check(from(sourcesOf(started, [one, two], null)) === 'kanji:三 word:三', 'in a public class, nothing new from before where one starts');
  const reviewed = { ...deal(one, [{ item: 'word:一', daysAgo: 9 }]), sources: sourcesOf(started, [one, two], null) };
  check(refs(todaySet(reviewed)).includes('word:一'), 'but what is known there comes back');
  const own = sourcesOf(null, [one, two], null, { order: { deck_id: null }, active: { decks: [{ deck_id: 'two', lesson: null }] } });
  check(from(own) === 'kanji:山 word:山', 'without a class: new ones out of the decks being learned');
  const known = { ...deal(one, [{ item: 'word:一', daysAgo: 9 }]), sources: own };
  check(refs(todaySet(known)).includes('word:一'), 'and what is known out of any');
  check(sourcesOf(null, [], null).length === 0, 'no decks, no cards');
}
{
  const homework = (title: string, due: string | null, done: number, rooms = ['r']) =>
    ({ title, due_at: due, classroom_ids: rooms, submissions: null, parts: [{ done, total: 1, is_open: true }] }) as unknown as Assignment;
  const all = [homework('no date', null, 0), homework('later', '2026-06-20T00:00:00Z', 0), homework('sooner', '2026-06-17T00:00:00Z', 0),
    homework('done', '2026-06-16T00:00:00Z', 1), homework('closed', '2026-06-01T00:00:00Z', 0), homework('elsewhere', '2026-06-16T00:00:00Z', 0, ['other'])];
  check(nextHomework(all, 'r', NOW)?.title === 'sooner', 'homework: the next one of the class that can still be done');
  check(nextHomework(all, null, NOW)?.title === 'elsewhere' && nextHomework([all[3], all[4]], 'r', NOW) === null, 'of any class outside one, or none');
}

console.log('kanji counted as known, for showing words in them');
{
  const lessons = [['一', '二'], ['三'], ['四'], ['五']];
  const course = deckOf('course', lessons.map((kanji) => kanji.map((one) => ({ kanji: one, words: [{ surface: one }] }))));
  course.lessons = (course.lessons ?? []).map((lesson, index) => ({ ...lesson, kanji: lessons[index] }));
  const own = deckOf('own', [[{ kanji: '山', words: [{ surface: '山' }] }]]);
  const looked = deckOf('looked', [[{ kanji: '川', words: [{ surface: '川' }] }]]);
  const sources: Deal['sources'] = [
    { deck: course, introduces: true, pool: { lessonKeys: ['L3'] }, skips: new Set(['一']) },
    { deck: own, introduces: true },
    { deck: looked, introduces: false },
  ];
  const known = [...knownKanji(sources, scheduleOf([{ item: 'kanji:海', daysAgo: 1 }, { item: 'word:x', daysAgo: 1 }]))].sort().join('');
  check(known === [...'一二三四山海'].sort().join(''), `up to where each deck is studied, and what was met (${known})`);
}

console.log(failures ? `\n${failures} failure(s)` : '\nall schedule checks passed');
process.exit(failures ? 1 : 0);
