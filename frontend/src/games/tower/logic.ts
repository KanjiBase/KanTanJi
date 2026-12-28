/**
 * The tower defence game's rules, without drawing or the API: enemies walk a
 * path, one per item of the session; a tower fires when its question about
 * the leading enemy is answered right. A missed item, or one that got
 * through, comes back in the next wave. The clock stops while a question is
 * open: the game hurries nobody into guessing.
 *
 * Plain data in, plain data out, so `scripts/check-tower.mts` can play it.
 */

export type Point = { x: number; y: number };

/** The path, in fractions of the board: in from the left, three bends, out to the right. */
export const PATH: readonly Point[] = [
  { x: 0, y: 0.18 },
  { x: 0.78, y: 0.18 },
  { x: 0.78, y: 0.5 },
  { x: 0.22, y: 0.5 },
  { x: 0.22, y: 0.82 },
  { x: 1, y: 0.82 },
];

export const WAVES = 6;
export const LIVES = 5;
/** Between two enemies of a wave. */
const SPAWN_GAP_MS = 1600;
/** Of the path per second: about fifteen seconds from one end to the other in the first wave. */
const BASE_SPEED = 0.065;
const SPEED_PER_WAVE = 0.01;
/** Before the next wave starts. */
const WAVE_PAUSE_MS = 2500;

export type Tower = 'archer' | 'mage';

export type Enemy = {
  id: number;
  item: string;
  wave: number;
  spawnAt: number;
  speed: number;
  /** Shown once a question about it has shown the word. */
  label: string | null;
  state: 'waiting' | 'walking' | 'defeated' | 'escaped';
};

export type Run = {
  clock: number;
  wave: number;
  lives: number;
  enemies: Enemy[];
  /** Items in the order they come: missed ones first in the next wave. */
  queue: string[];
  missed: string[];
  nextId: number;
  /** When the next wave may start, once the current one is over. */
  nextWaveAt: number | null;
  over: boolean;
  defeated: number;
};

export function startRun(items: readonly string[]): Run {
  const run: Run = {
    clock: 0, wave: 0, lives: LIVES, enemies: [], queue: [...items], missed: [], nextId: 1,
    nextWaveAt: 0, over: items.length === 0, defeated: 0,
  };
  return run;
}

/** How many enemies a wave brings: a few more each time, never more than there are items. */
export function waveSize(wave: number, items: number): number {
  return Math.max(1, Math.min(items, 2 + wave));
}

function launchWave(run: Run, items: number): void {
  run.wave += 1;
  const size = waveSize(run.wave, items);
  // Missed items first, then the rest in turn.
  const order = [...run.missed, ...run.queue.filter((item) => !run.missed.includes(item))];
  run.missed = [];
  const chosen = order.slice(0, size);
  run.queue = [...order.slice(size), ...chosen];
  chosen.forEach((item, place) => {
    run.enemies.push({
      id: run.nextId++,
      item,
      wave: run.wave,
      spawnAt: run.clock + place * SPAWN_GAP_MS,
      speed: BASE_SPEED + SPEED_PER_WAVE * (run.wave - 1),
      label: null,
      state: 'waiting',
    });
  });
  run.nextWaveAt = null;
}

/** How far along the path an enemy is, 0 to 1. */
export function progressOf(enemy: Enemy, clock: number): number {
  return Math.max(0, ((clock - enemy.spawnAt) / 1000) * enemy.speed);
}

export type TickEvent = { kind: 'escaped'; enemy: Enemy } | { kind: 'wave'; wave: number } | { kind: 'over' };

/** Moves the game on by `ms`, unless it is paused. */
export function tick(run: Run, ms: number, itemCount: number): TickEvent[] {
  if (run.over) return [];
  const events: TickEvent[] = [];
  run.clock += ms;
  for (const enemy of run.enemies) {
    if (enemy.state === 'waiting' && run.clock >= enemy.spawnAt) enemy.state = 'walking';
    if (enemy.state === 'walking' && progressOf(enemy, run.clock) >= 1) {
      enemy.state = 'escaped';
      run.lives -= 1;
      if (!run.missed.includes(enemy.item)) run.missed.push(enemy.item);
      events.push({ kind: 'escaped', enemy });
    }
  }
  if (run.lives <= 0) {
    run.over = true;
    events.push({ kind: 'over' });
    return events;
  }
  const active = run.enemies.some((enemy) => enemy.state === 'waiting' || enemy.state === 'walking');
  if (!active) {
    if (run.wave >= WAVES) {
      run.over = true;
      events.push({ kind: 'over' });
    } else if (run.nextWaveAt === null) {
      run.nextWaveAt = run.clock + (run.wave === 0 ? 0 : WAVE_PAUSE_MS);
    } else if (run.clock >= run.nextWaveAt) {
      launchWave(run, itemCount);
      events.push({ kind: 'wave', wave: run.wave });
    }
  }
  return events;
}

/** The enemy furthest along, which a tower aims at. */
export function leading(run: Run): Enemy | null {
  let best: Enemy | null = null;
  for (const enemy of run.enemies) {
    if (enemy.state !== 'walking') continue;
    if (!best || progressOf(enemy, run.clock) > progressOf(best, run.clock)) best = enemy;
  }
  return best;
}

/** A tower's question about an enemy was answered: right brings it down, wrong lets it walk on. */
export function resolve(run: Run, enemyId: number, right: boolean, label: string | null): void {
  const enemy = run.enemies.find((one) => one.id === enemyId);
  if (!enemy) return;
  if (label) enemy.label = label;
  if (enemy.state !== 'walking') return;
  if (right) {
    enemy.state = 'defeated';
    run.defeated += 1;
  } else if (!run.missed.includes(enemy.item)) {
    run.missed.push(enemy.item);
  }
}

const SEGMENTS = PATH.slice(1).map((end, index) => {
  const start = PATH[index];
  return { start, end, length: Math.hypot(end.x - start.x, end.y - start.y) };
});
const TOTAL = SEGMENTS.reduce((sum, segment) => sum + segment.length, 0);

/** Where on the board a point `fraction` of the way along the path is. */
export function pathPoint(fraction: number): Point {
  'worklet';
  let left = Math.min(1, Math.max(0, fraction)) * TOTAL;
  for (const { start, end, length } of SEGMENTS) {
    if (left <= length) {
      const share = length === 0 ? 0 : left / length;
      return { x: start.x + (end.x - start.x) * share, y: start.y + (end.y - start.y) * share };
    }
    left -= length;
  }
  return PATH[PATH.length - 1];
}
