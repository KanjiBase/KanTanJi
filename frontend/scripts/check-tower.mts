/**
 * Plays the tower defence game's rules (`src/games/tower/logic.ts`) without
 * drawing anything.
 *
 *   npm run check:tower        # no server needed
 */

import { leading, LIVES, pathPoint, resolve, startRun, tick, WAVES, waveSize } from '../src/games/tower/logic.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}
const near = (a: number, b: number) => Math.abs(a - b) < 1e-9;

console.log('the path');
check(near(pathPoint(0).x, 0) && near(pathPoint(0).y, 0.18), 'starts on the left');
check(near(pathPoint(1).x, 1) && near(pathPoint(1).y, 0.82), 'ends on the right');
check(near(pathPoint(2).x, 1) && near(pathPoint(-1).x, 0), 'stays on the board');

console.log('waves');
check(waveSize(1, 12) === 3 && waveSize(6, 12) === 8 && waveSize(6, 4) === 4, 'grow, but never past the items');
const items = Array.from({ length: 12 }, (_, i) => `word:${i}`);

{
  const run = startRun(items);
  tick(run, 100, items.length);
  check(run.wave === 1 && run.enemies.length === 3, 'the first wave comes at once');
  tick(run, 100, items.length);
  const first = leading(run);
  check(first?.item === 'word:0', 'the first enemy leads');
  resolve(run, first!.id, true, '山');
  check(run.defeated === 1 && first!.state === 'defeated' && first!.label === '山', 'a right answer brings it down');
  tick(run, 2000, items.length);
  const second = leading(run)!;
  resolve(run, second.id, false, '川');
  check(second.state === 'walking' && run.missed.includes(second.item), 'a wrong one lets it walk on, and it comes back');
  // Let the rest walk off the end.
  for (let i = 0; i < 400 && run.wave === 1; i++) tick(run, 100, items.length);
  check(run.lives === LIVES - 2, 'every enemy that gets through costs a life');
  check(run.wave === 2 && run.enemies.filter((e) => e.wave === 2)[0].item === second.item, 'missed words lead the next wave');
}

{
  const run = startRun(items);
  let waves = 0;
  for (let i = 0; i < 20000 && !run.over; i++) {
    const events = tick(run, 100, items.length);
    waves += events.filter((event) => event.kind === 'wave').length;
    const target = leading(run);
    if (target) resolve(run, target.id, true, null);
  }
  check(run.over && run.lives === LIVES && waves === WAVES, `answering everything holds all ${WAVES} waves`);
}

{
  const run = startRun(items);
  for (let i = 0; i < 20000 && !run.over; i++) tick(run, 100, items.length);
  check(run.over && run.lives === 0, 'answering nothing loses');
}

check(startRun([]).over, 'nothing to play with is over before it starts');

if (failures) {
  console.error(`\n${failures} failed`);
  process.exit(1);
}
console.log('\nall passed');
