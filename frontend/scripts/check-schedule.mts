/**
 * Checks the schedule on the device: that an answer does to it what the
 * server's does (`data/schedule-fixtures.json`, also checked by
 * `backend/tests/kantanji/test_schedule.py`).
 *
 *   npm run check:schedule        # no server needed
 */

import { readFileSync } from 'node:fs';

import { refOf } from '../src/exercises/items.ts';
import { nextHomework } from '../src/lib/homework.ts';
import { doneToday, drawSet, newSet, sourcesOf, todaySet, trickySet, withOutlines, type Deal } from '../src/lib/today.ts';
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
type Word = { surface: string; level?: number };
/** A deck whose every lesson teaches kanji with words; a kanji means itself. */
function deckOf(id: string, lessons: { kanji: string; words: Word[] }[][]): DeckDetail {
  return {
    id,
    languages: ['en'],
    lessons: lessons.map((_, index) => ({ key: `L${index + 1}`, name: '', kanji: [] })),
    entries: lessons.flatMap((entries, index) =>
      entries.map(({ kanji, words }) => ({
        kanji, kunyomi: [], onyomi: [], meanings: { en: kanji }, lesson: `L${index + 1}`,
        vocab: words.map(({ surface, level = 0 }) => ({
          id: surface, deck_id: id, kanji, tango_raw: surface, surface, reading: surface, segments: [],
          imi: surface, meanings: { en: surface }, library: true, level,
        })),
      })),
    ),
  } as unknown as DeckDetail;
}
type Known = { item: string; skill?: 'meaning' | 'recall' | 'writing'; daysAgo: number; stability?: number; difficulty?: number; lapses?: number };
const scheduleOf = (known: Known[]): Schedule => ({
  last_cards_at: null,
  states: known.map(({ item, skill = 'meaning', daysAgo, stability = 1, difficulty = 5, lapses = 0 }) => ({
    item, skill, stability, difficulty, lapses, reviews: 1, last_reviewed_at: new Date(NOW - daysAgo * DAY).toISOString(),
  })),
});
const deal = (deck: DeckDetail, known: Known[], more: Partial<Deal> = {}): Deal => ({
  sources: [{ deck, introduces: true }], schedule: scheduleOf(known), language: 'en', size: 10, now: NOW, utcOffsetMinutes: 0, ...more,
});
const refs = (cards: FlashCard[]) => cards.map((card) => refOf(card.item));
const list = (cards: FlashCard[]) => refs(cards).join(' ');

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
  check(list(newSet(deal(course, []))) === 'kanji:一 word:一 kanji:二 word:二 word:一二', `new: lesson by lesson, a kanji before its words, later kanji not yet (${list(newSet(deal(course, [])))})`);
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
  const own = sourcesOf(null, [one, two], { deck_id: 'two' });
  check(from(own) === 'kanji:山 word:山', 'without a class: new ones out of the deck practised last');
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

console.log(failures ? `\n${failures} failure(s)` : '\nall schedule checks passed');
process.exit(failures ? 1 : 0);
