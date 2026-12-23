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

import {
  careFor,
  classifyPractice,
  dayComplete,
  DEFAULT_RULES,
  earnsPracticeChest,
  localDay,
  nextStreak,
  queuedPractices,
  replay,
  streakView,
  type QueuedPractice,
} from '../src/offline/garden.ts';
import type { GardenState, Plant, StreakDay } from '../src/types/index.ts';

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

// The device never queues a session below zero (mistakes cost only what it
// earned), but replay floors the balance at zero anyway, as the server's
// wallet does — and a purchase queued after it is refused, as the server
// refuses it replaying the same queue in the same order.
const costly = replay(
  base,
  [
    op('practice.finished', { completed_at: new Date(now - 30 * 60_000).toISOString(), local_bamboo: -150 }),
    op('garden.place', { client_item_id: 'd', plant_id: 'lantern', x: 0.5, y: 0.5 }), // 0 left: refused
    op('practice.finished', { completed_at: new Date(now - 20 * 60_000).toISOString(), local_bamboo: 45 }),
    op('garden.place', { client_item_id: 'e', plant_id: 'lantern', x: 0.5, y: 0.5 }), // 45: affordable
  ],
  plants,
  rules,
  now,
);
check(
  costly.garden.bamboo === 45 - 40 && costly.garden.items.map((item) => item.client_id).join(',') === 'e',
  `a costly session stops at zero; the purchase after it is refused, the one after earning is not (${costly.garden.bamboo}, ${costly.garden.items.map((i) => i.client_id)})`,
);
check(costly.pending.earned === -105, `pending bamboo is the sessions' net (${costly.pending.earned})`);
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

console.log('\n--- the inventory ---');
const shelfBase: GardenState = { ...base, bamboo: 5, inventory: { torii: 1 } };
const shelved = replay(
  shelfBase,
  [
    op('garden.place', { client_item_id: 's1', plant_id: 'torii', x: 0.5, y: 0.5, from_inventory: true }),
    op('garden.place', { client_item_id: 's2', plant_id: 'torii', x: 0.6, y: 0.5, from_inventory: true }), // none left
  ],
  plants,
  rules,
  now,
);
check(shelved.garden.items.length === 1 && shelved.garden.items[0].from_inventory === true, 'a shelf item is placed, and only as many as are owned');
check(shelved.garden.bamboo === 5 && Object.keys(shelved.garden.inventory ?? {}).length === 0, 'placing from the shelf is free and empties it');
const putBack = replay(
  shelfBase,
  [
    op('garden.place', { client_item_id: 's1', plant_id: 'torii', x: 0.5, y: 0.5, from_inventory: true }),
    op('garden.remove', { item: { client_id: 's1' } }),
  ],
  plants,
  rules,
  now,
);
check(putBack.garden.inventory?.torii === 1 && putBack.garden.bamboo === 5, 'removing it puts it back on the shelf, with no refund');
const cleared = replay(
  {
    ...shelfBase,
    inventory: {},
    items: [
      { id: 1, plant_id: 'torii', x: 0.5, y: 0.5, scale: 1, z: 1, planted_at: '', from_inventory: true },
      { id: 2, plant_id: 'lantern', x: 0.2, y: 0.5, scale: 1, z: 2, planted_at: '' },
    ],
  },
  [op('garden.clear', {})],
  plants,
  rules,
  now,
);
check(cleared.garden.inventory?.torii === 1 && cleared.garden.bamboo === 5 + 20, 'clearing: the won item back on the shelf, the bought one refunded');

console.log('\n--- the streak, against the shared fixtures ---');
type StreakFixtures = {
  rules: { streak_days: number; streak_perfect: number; streak_half_sessions: number; streak_half_ratio: number; streak_min_questions: number };
  practices: { score: number; max_score: number; counts: boolean; perfect: boolean; qualifying: boolean }[];
  days: { perfect: number; qualifying: number; complete: boolean }[];
  views: { name: string; today: string; days: StreakDay[]; queued: QueuedPractice[]; expect: { run: number; today_complete: boolean; today_perfect: number; today_qualifying: number; filled: number } }[];
  practice_chests: { score: number; max_score: number; min_ratio: number; earns: boolean }[];
};
const streak = JSON.parse(
  readFileSync(new URL('../../data/streak-fixtures.json', import.meta.url), 'utf-8'),
) as StreakFixtures;
const streakRules = { ...DEFAULT_RULES, ...streak.rules };
for (const key of Object.keys(streak.rules) as (keyof StreakFixtures['rules'])[]) {
  check(DEFAULT_RULES[key] === streak.rules[key], `the device's default ${key} matches the server's (${DEFAULT_RULES[key]})`);
}
for (const c of streak.practices) {
  const kind = classifyPractice(c.score, c.max_score, streakRules);
  check(
    (kind !== null) === c.counts && (kind === null || (kind[0] === c.perfect && kind[1] === c.qualifying)),
    `practice ${c.score}/${c.max_score}: ${kind === null ? 'does not count' : `perfect ${kind[0]}, qualifying ${kind[1]}`}`,
  );
}
for (const c of streak.days) {
  check(dayComplete(c.perfect, c.qualifying, streakRules) === c.complete, `day with ${c.perfect} perfect, ${c.qualifying} qualifying: ${c.complete ? 'complete' : 'not yet'}`);
}
for (const c of streak.views) {
  const view = streakView(c.days, c.queued, c.today, streakRules);
  const e = c.expect;
  check(
    view.run === e.run && view.todayComplete === e.today_complete && view.todayPerfect === e.today_perfect &&
      view.todayQualifying === e.today_qualifying && view.filled === e.filled,
    `${c.name}: run ${view.run}, today ${view.todayComplete ? 'done' : `${view.todayQualifying} qualifying`}, ${view.filled} filled`,
  );
}

console.log('\n--- the practice chest, against the shared fixtures ---');
const giving = (minRatio: number) => ({
  ...streakRules,
  practice_chest: { id: 'cards', name: { en: 'Card chest' }, min_ratio: minRatio },
});
for (const c of streak.practice_chests) {
  const earns = earnsPracticeChest(c.score, c.max_score, giving(c.min_ratio));
  check(earns === c.earns, `${c.score}/${c.max_score} with ${c.min_ratio * 100}% needed: ${earns ? 'a chest' : 'none'}`);
}
check(!earnsPracticeChest(10, 10, streakRules), 'no chest given for practice (an older server): none, however good');

// The queue's chests: counted for the page, given by the server once synced.
const chestBase: GardenState = {
  bamboo: 0,
  ground: 'grass',
  items: [],
  grounds: ['grass'],
  care: careFor(now, rules.recovery_sessions, now, rules),
  owned_chests: { cards: 1 },
};
const chestQueue = [
  op('practice.finished', { completed_at: new Date(now).toISOString(), local_bamboo: 30, local_score: 4, local_max_score: 5 }),
  op('practice.finished', { completed_at: new Date(now).toISOString(), local_bamboo: 0, local_score: 1, local_max_score: 5 }),
  op('practice.finished', { completed_at: new Date(now).toISOString(), local_bamboo: 40, local_score: 4, local_max_score: 4 }),
  op('practice.finished', { completed_at: new Date(now).toISOString(), local_bamboo: 10 }), // an older entry, no score
  op('practice.finished', { completed_at: new Date(now).toISOString(), local_bamboo: 50, local_score: 10, local_max_score: 10 }),
];
const withChests = replay(chestBase, chestQueue, [], giving(0.5), now);
check(withChests.pending.chests === 2, `of five queued practices, 4/5 and 10/10 will be given a chest (${withChests.pending.chests})`);
check(withChests.garden.owned_chests?.cards === 1, 'the chests that can be opened are still only the server\'s');
check(replay(chestBase, chestQueue, [], streakRules, now).pending.chests === 0, 'none when no chest is given for practice');

// Flash cards: paid by how many, and the day counts once there are enough of them.
const cardsAt = (cards: number) =>
  op('practice.finished', { completed_at: new Date(now).toISOString(), utc_offset_minutes: 0, local_cards: cards });
const cardDay = { ...chestBase, streak_days: [{ day: localDay(now, 0), perfect: 0, qualifying: 0, cards: 2 }] };
const twoSets = replay(cardDay, [cardsAt(3), cardsAt(20)], [], giving(0.5), now);
check(twoSets.garden.bamboo === 90, `18 of 23 more cards are paid after 2 synced ones (${twoSets.garden.bamboo})`);
check(twoSets.pending.chests === 1, 'one chest a day for cards');
const cardView = (cards: number[]) =>
  streakView(cardDay.streak_days, queuedPractices(cards.map(cardsAt)), localDay(now, 0), streakRules);
check(!cardView([2]).todayComplete && cardView([2, 1]).todayComplete, 'the fifth card of a day makes it count');

// The queue's practices land on the device's local day, as the server will count them.
const lateNight = Date.UTC(2026, 9, 31, 23, 30);
const local = queuedPractices([
  op('practice.finished', { completed_at: new Date(lateNight).toISOString(), utc_offset_minutes: 60, local_score: 5, local_max_score: 5 }),
  op('practice.finished', { completed_at: new Date(lateNight).toISOString(), utc_offset_minutes: -300, local_score: 5, local_max_score: 5 }),
  op('practice.finished', { completed_at: new Date(lateNight).toISOString(), local_bamboo: 10 }), // an older entry, no score
]);
check(
  local.length === 2 && local[0].day === '2026-11-01' && local[1].day === '2026-10-31',
  `23:30 UTC is 1 Nov in Prague and 31 Oct in New York (${local.map((p) => p.day).join(', ')})`,
);
check(localDay(lateNight, 60) === '2026-11-01' && localDay(lateNight, 0) === '2026-10-31', 'localDay shifts by the offset');

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log('\nOK — the device runs the garden the way the server does');
