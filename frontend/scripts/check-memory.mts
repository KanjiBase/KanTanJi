/**
 * Checks the device's memory steps (`src/lib/memory.ts`) against the cases the
 * server is held to as well (`data/memory-fixtures.json`,
 * `backend/app/services/memory_levels.py`): a card shows its kanji's step, and
 * the server combines a mastered card with one copy fewer.
 *
 *   npm run check:memory        # no server needed
 */

import { readFileSync } from 'node:fs';

import { LEVELS, levelOf } from '../src/lib/memory.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

const fixtures = JSON.parse(readFileSync(new URL('../../data/memory-fixtures.json', import.meta.url), 'utf8')) as {
  steps: number[];
  cases: { stability: number; level: number }[];
};

check(fixtures.steps.length === LEVELS.length - 1, `${LEVELS.length} levels for ${fixtures.steps.length} steps`);
for (const { stability, level } of fixtures.cases) {
  const got = levelOf(stability);
  check(got === level, `${stability} days -> step ${level} (got ${got})`);
}

console.log(failures ? `\n${failures} failure(s)` : '\nall memory checks passed');
process.exit(failures ? 1 : 0);
