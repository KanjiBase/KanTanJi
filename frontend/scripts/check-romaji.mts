/**
 * Checks the answer box's romaji -> kana (`src/lib/romaji.ts`) against
 * `data/romaji-fixtures.json`. Yashiro's port (`games/yashiro/input/romaji.gd`)
 * runs the same fixtures in `games/yashiro/tests/input/test_romaji.gd`.
 *
 *   npm run check:romaji          # no server needed
 */

import { readFileSync } from 'node:fs';

import { isFullyConverted, romajiToKana } from '../src/lib/romaji.ts';

type Case = { typed: string; final: boolean; kana: string; why?: string };
type Converted = { text: string; converted: boolean };

const fixtures = JSON.parse(
  readFileSync(new URL('../../data/romaji-fixtures.json', import.meta.url), 'utf8'),
) as { cases: Case[]; fully_converted: Converted[] };

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

console.log(`romaji -> kana (${fixtures.cases.length} cases)`);
for (const c of fixtures.cases) {
  const got = romajiToKana(c.typed, { final: c.final });
  const mode = c.final ? 'final ' : 'typing';
  check(got === c.kana, `${JSON.stringify(c.typed)} ${mode} -> ${got}${got === c.kana ? '' : ` (want ${c.kana})`}`);
}

console.log('isFullyConverted');
for (const c of fixtures.fully_converted) {
  const got = isFullyConverted(c.text);
  check(got === c.converted, `${JSON.stringify(c.text)} -> ${got}`);
}

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log('\nOK');
