/**
 * Checks the TypeScript grading port against the shared fixtures.
 *
 * The same rules live in `backend/app/services/kana.py` and in
 * `frontend/src/offline/kana.ts`, because practice has to run offline. This
 * script and `backend/smoke_test.py` read the *same* fixture file, so the two
 * implementations cannot quietly drift apart.
 *
 *   npm run check:grading
 *
 * The `.mts` extension forces ESM without needing `"type": "module"` in
 * package.json, which would change how Metro resolves the app itself.
 *
 * (Node 22.13+ is already required by Expo SDK 57, so this needs no extra
 * dependency. `kana.ts` has only a type-only import, which strip-types erases,
 * so it runs standalone.)
 */

import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { creditFor, diffReadings, normaliseReading } from '../src/offline/kana.ts';

type Fixture = {
  typed: string;
  expected: string;
  distance: number;
  credit: number;
  why: string;
};

const here = dirname(fileURLToPath(import.meta.url));
const fixturePath = join(here, '..', '..', 'data', 'grading-fixtures.json');
const { cases } = JSON.parse(readFileSync(fixturePath, 'utf8')) as { cases: Fixture[] };

let failures = 0;

console.log(`--- grading port vs ${cases.length} shared fixtures ---`);
for (const fixture of cases) {
  const normalised = normaliseReading(fixture.typed);
  const { distance, cells } = diffReadings(normalised, fixture.expected);
  const credit = creditFor(distance);

  const ok = distance === fixture.distance && credit === fixture.credit;
  if (!ok) failures += 1;

  const marks = cells.map((cell) => (cell.status === 'match' ? '○' : '✗')).join('');
  console.log(
    `${ok ? '  ok  ' : '  FAIL'} ${fixture.typed.padEnd(14)} vs ${fixture.expected.padEnd(10)} ` +
      `distance=${distance} credit=${credit} ${marks}   (${fixture.why})`,
  );
  if (!ok) {
    console.log(`        expected distance=${fixture.distance} credit=${fixture.credit}`);
  }
}

// The alignment matters as much as the number: it is what highlights the wrong
// characters, so check it reconstructs both strings.
for (const fixture of cases) {
  const normalised = normaliseReading(fixture.typed);
  const { cells } = diffReadings(normalised, fixture.expected);
  const rebuiltActual = cells.map((c) => c.actual ?? '').join('');
  const rebuiltExpected = cells.map((c) => c.expected ?? '').join('');
  if (rebuiltActual !== normalised || rebuiltExpected !== fixture.expected) {
    failures += 1;
    console.log(
      `  FAIL alignment does not reconstruct: ${rebuiltActual!}/${rebuiltExpected} ` +
        `!= ${normalised}/${fixture.expected}`,
    );
  }
}

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log('\nOK');
