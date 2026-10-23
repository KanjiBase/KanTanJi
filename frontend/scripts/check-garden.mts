/**
 * Checks the device's garden against the server's rules.
 *
 * The garden runs on the device now — it wilts, recovers, and sells things
 * offline — so a TypeScript port of `garden_service.py` decides what the
 * learner sees until the next sync. This checks that port against
 * `data/care-fixtures.json`, the same table `backend/smoke_test.py` checks the
 * server against, and checks that replaying the queue prices, refuses and
 * refunds things the way the server will.
 *
 *   npm run check:garden        # no server needed
 */

import { readFileSync } from 'node:fs';

import { careFor, DEFAULT_RULES, nextStreak, replay } from '../src/offline/garden.ts';
import type { GardenState, Plant } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type CareCase = {
  idle_hours: number | null;
  streak: number;
  stage: string;
  sessions_to_recover: number;
  health: number;
  why: string;
};
type StreakCase = { gap_hours: number | null; streak: number; next: number; why: string };

const fixtures = JSON.parse(
  readFileSync(new URL('../../data/care-fixtures.json', import.meta.url), 'utf-8'),
) as { idle_hours: number; recovery_sessions: number; care: CareCase[]; next_streak: StreakCase[] };

const rules = {
  ...DEFAULT_RULES,
  idle_hours: fixtures.idle_hours,
  recovery_sessions: fixtures.recovery_sessions,
};
const HOUR = 3_600_000;
const now = Date.now();

console.log('--- care clock, against the shared fixtures ---');
for (const c of fixtures.care) {
  const last = c.idle_hours === null ? null : now - c.idle_hours * HOUR;
  const care = careFor(last, c.streak, now, rules);
  check(
    care.stage === c.stage &&
      care.sessions_to_recover === c.sessions_to_recover &&
      Math.abs(care.health - c.health) < 1e-3,
    `${c.why}: ${care.stage}, ${care.sessions_to_recover} to go, health ${care.health.toFixed(3)}`,
  );
}
for (const c of fixtures.next_streak) {
  const last = c.gap_hours === null ? null : now - c.gap_hours * HOUR;
  check(nextStreak(last, c.streak, now, rules) === c.next, `next streak — ${c.why}`);
}

console.log('\n--- replaying the queue ---');
const plants: Plant[] = [
  { id: 'lantern', name: 'Lantern', name_ja: '灯籠', emoji: '🏮', cost: 40, category: 'decor', description: '' },
  { id: 'torii', name: 'Torii', name_ja: '鳥居', emoji: '⛩️', cost: 140, category: 'decor', description: '' },
];
const base: GardenState = {
  bamboo: 100,
  ground: 'grass',
  grounds: ['dirt', 'grass', 'moss', 'sand'],
  items: [],
  // Neglected: last practised four days ago, streak broken.
  care: careFor(now - 96 * HOUR, rules.recovery_sessions, now, rules),
};
check(base.care.stage === 'wilted', 'the starting garden is wilted');

let seq = 0;
const op = (kind: string, fields: Record<string, unknown>, minutesAgo = 0) => ({
  op_id: `op-${(seq += 1)}`,
  kind,
  created_at: new Date(now - minutesAgo * 60_000).toISOString(),
  ...fields,
});

const queue = [
  op('garden.place', { client_item_id: 'a', plant_id: 'lantern', x: 0.2, y: 0.5, scale: 9 }),
  op('garden.place', { client_item_id: 'b', plant_id: 'torii', x: 0.5, y: 0.5 }), // 60 left: refused
  op('practice.finished', { completed_at: new Date(now - 30 * 60_000).toISOString(), local_bamboo: 80 }),
  op('practice.finished', { completed_at: new Date(now - 20 * 60_000).toISOString(), local_bamboo: 20 }),
  op('garden.place', { client_item_id: 'c', plant_id: 'torii', x: 0.7, y: 0.4 }), // 160: affordable now
  op('garden.update', { item: { client_id: 'a' }, x: 0.9, bring_to_front: true }),
  op('garden.remove', { item: { client_id: 'nope' } }), // refused: not there
  op('garden.ground', { ground: 'moss' }),
];
const { garden, pending } = replay(base, queue, plants, rules, now);

check(
  garden.items.map((item) => item.client_id).join(',') === 'c,a',
  `the refused torii is skipped; order back-to-front is c,a (${garden.items.map((i) => i.client_id)})`,
);
check(garden.bamboo === 100 - 40 + 80 + 20 - 140, `bamboo: spent, earned, spent again (${garden.bamboo})`);
const lantern = garden.items.find((item) => item.client_id === 'a');
check(lantern?.scale === rules.max_scale, 'scale is clamped to the server limit');
check(lantern?.x === 0.9 && lantern.z > garden.items[0].z, 'moved and brought to front');
check((lantern?.id ?? 0) < 0, 'an item placed offline has a negative, temporary id');
check(garden.ground === 'moss', 'ground changed');
check(pending.practices === 2 && pending.earned === 100, 'two practices and their estimated bamboo are pending');
check(
  garden.care.stage === 'recovering' && garden.care.sessions_to_recover === rules.recovery_sessions - 2,
  `two queued sessions after a gap start the recovery (${garden.care.stage}, ${garden.care.sessions_to_recover} to go)`,
);

// A practice synced late (older than the last one) earns but does not move care.
const late = replay(
  base,
  [
    op('practice.finished', { completed_at: new Date(now - 10 * 60_000).toISOString(), local_bamboo: 0 }),
    op('practice.finished', { completed_at: new Date(now - 300 * 60_000).toISOString(), local_bamboo: 10 }),
  ],
  plants,
  rules,
  now,
);
check(late.garden.bamboo === 110, 'an out-of-order practice still earns');
check(late.garden.care.sessions_to_recover === rules.recovery_sessions - 1, 'but does not count towards care');

// Refunds follow the server: half the price, rounded down.
const refunded = replay(
  { ...base, bamboo: 0, items: [{ id: 7, plant_id: 'lantern', x: 0.5, y: 0.5, scale: 1, z: 1, planted_at: '' }] },
  [op('garden.remove', { item: { id: 7 } })],
  plants,
  rules,
  now,
);
check(refunded.garden.bamboo === 20 && refunded.garden.items.length === 0, 'removing refunds half the price');

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log('\nOK — the device runs the garden the way the server does');
