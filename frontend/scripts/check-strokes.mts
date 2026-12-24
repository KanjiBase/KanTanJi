/**
 * Checks which drawn lines are taken for a stroke of a kanji
 * (`data/stroke-fixtures.json`), and that every stroke is taken for itself.
 *
 *   npm run check:strokes        # no server needed
 */

import { readFileSync } from 'node:fs';

import { isStroke, lengthOf, resample, toSquare, type Point } from '../src/lib/strokes.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

const fixtures = JSON.parse(readFileSync(new URL('../../data/stroke-fixtures.json', import.meta.url), 'utf8')) as {
  medians: Record<string, Point[][]>;
  cases: { name: string; character: string; stroke: number; drawn: Point[]; ok: boolean }[];
};

for (const { name, character, stroke, drawn, ok } of fixtures.cases) {
  check(isStroke(drawn, fixtures.medians[character][stroke]) === ok, `${character} ${stroke + 1}: ${name} ${ok ? 'is' : 'is not'} it`);
}
for (const [character, medians] of Object.entries(fixtures.medians)) {
  check(medians.every((median) => isStroke(median, median)), `${character}: every stroke is itself`);
}
const line: Point[] = [[0, 0], [100, 0], [100, 300]];
const even = resample(line, 5);
check(JSON.stringify(even) === '[[0,0],[100,0],[100,100],[100,200],[100,300]]' && lengthOf(line) === 400, 'a line is cut into even pieces');
check(JSON.stringify([toSquare(0, 0, 300), toSquare(300, 300, 300)]) === '[[0,900],[1024,-124]]', 'the pad is the square of the strokes, its y axis upside down');

console.log(failures ? `\n${failures} failure(s)` : '\nall stroke checks passed');
process.exit(failures ? 1 : 0);
