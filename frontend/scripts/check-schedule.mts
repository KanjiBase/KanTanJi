/**
 * Checks the schedule on the device: that an answer does to it what the
 * server's does (`data/schedule-fixtures.json`, also checked by
 * `backend/tests/kantanji/test_schedule.py`).
 *
 *   npm run check:schedule        # no server needed
 */

import { readFileSync } from 'node:fs';

import { EMPTY_SCHEDULE, withPractice } from '../src/lib/schedule.ts';
import { interval, ratingOf, retrievability, review, type Memory, type Rating } from '../src/offline/fsrs.ts';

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
  const old = { op_id: 'x', kind: 'practice.finished', created_at: '', completed_at: all[0].completed_at };
  check(withPractice(EMPTY_SCHEDULE, [old]).states.length === 0, 'practice queued by an earlier version is waited for');
}

console.log(failures ? `\n${failures} failure(s)` : '\nall schedule checks passed');
process.exit(failures ? 1 : 0);
