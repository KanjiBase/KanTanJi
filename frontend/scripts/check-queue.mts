/**
 * Checks on the device which items a game session is dealt, against
 * `data/queue-fixtures.json` (the server's side:
 * `backend/tests/kantanji/test_practice_queue.py`).
 *
 *   npm run check:queue        # no server needed
 */

import { readFileSync } from 'node:fs';

import { deal, type Mix } from '../src/lib/queue.ts';
import type { ItemState } from '../src/lib/schedule.ts';

let failures = 0;
function check(ok: boolean, label: string, detail = ''): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}${ok ? '' : `\n        ${detail}`}`);
}

type Case = {
  name: string;
  candidates: { item: string; new_order?: number }[];
  skills: string[];
  size: number;
  mix: Mix;
  offset: number;
  dealt: [string, string][];
};
const fixtures = JSON.parse(
  readFileSync(new URL('../../data/queue-fixtures.json', import.meta.url), 'utf8'),
) as { now: string; states: ItemState[]; cases: Case[] };

console.log('queue');
for (const c of fixtures.cases) {
  const got = deal(
    c.candidates.map((one) => ({ item: one.item, newOrder: one.new_order })),
    fixtures.states,
    { skills: c.skills, size: c.size, now: Date.parse(fixtures.now), utcOffsetMinutes: c.offset, mix: c.mix },
  ).map((one) => [one.item, one.standing]);
  check(JSON.stringify(got) === JSON.stringify(c.dealt), c.name, JSON.stringify(got));
}

if (failures) {
  console.error(`\n${failures} failed`);
  process.exit(1);
}
console.log('\nall passed');
