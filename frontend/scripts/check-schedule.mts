/**
 * Checks the schedule on the device: that an answer does to it what the
 * server's does (`data/schedule-fixtures.json`, also checked by
 * `backend/tests/kantanji/test_schedule.py`).
 *
 *   npm run check:schedule        # no server needed
 */

import { readFileSync } from 'node:fs';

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

console.log(failures ? `\n${failures} failure(s)` : '\nall schedule checks passed');
process.exit(failures ? 1 : 0);
