/**
 * Checks on the device what an answer counts for, from the form of its
 * question, against `data/evidence-fixtures.json` (the server's side:
 * `backend/tests/kantanji/test_evidence.py`).
 *
 *   npm run check:evidence        # no server needed
 */

import { readFileSync } from 'node:fs';

import { weigh, type Form } from '../src/exercises/shared/evidence.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type Case = {
  name: string;
  form: Form;
  options?: number;
  credit: number;
  counts: number;
  schedules: boolean;
  self_graded: boolean;
};
const fixtures = JSON.parse(
  readFileSync(new URL('../../data/evidence-fixtures.json', import.meta.url), 'utf8'),
) as { cases: Case[]; invalid: { name: string; form: Form; options: number }[] };

console.log('evidence');
for (const c of fixtures.cases) {
  const got = weigh(c.form, c.credit, c.options ?? 0);
  check(
    got.counts === c.counts && got.schedules === c.schedules && got.selfGraded === c.self_graded,
    c.name,
  );
}
for (const c of fixtures.invalid) {
  let threw = false;
  try {
    weigh(c.form, 1, c.options);
  } catch {
    threw = true;
  }
  check(threw, c.name);
}

if (failures) {
  console.error(`\n${failures} failed`);
  process.exit(1);
}
console.log('\nall passed');
