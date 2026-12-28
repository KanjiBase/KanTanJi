import type {
  CareStage,
  GardenCare,
  GardenItem,
  GardenRules,
  GardenState,
  Ground,
  Plant,
  StreakDay,
} from '../types';
import { cardsPayout } from './payout';
import type { OutboxOp } from './store/types';

/**
 * The garden, run on the device.
 *
 * The screen shows the server's last copy of the garden with every queued
 * change replayed on top — purchases, moves, practice that has not synced yet.
 * When a sync comes back, the server's copy replaces the base and the replayed
 * changes are gone from the queue, so whatever the server decided wins.
 *
 * Two ports from `backend/app/services/garden_service.py` live here:
 *
 * - the **care clock** (`careFor`, `nextStreak`, `health`), so the garden wilts
 *   and recovers offline exactly as the server would draw it;
 * - the **shop rules** (`applyOps`), so a purchase made offline is priced,
 *   refused and refunded the same way it will be when it is replayed.
 *
 * Both are checked against `data/care-fixtures.json`, the same table the
 * server's tests use (`npm run check:garden`).
 *
 * A third port is the **streak** (`classifyPractice`, `streakView`): which
 * days count towards the next chest, including practice still in the queue.
 * It is checked against `data/streak-fixtures.json`, as is the **practice
 * chest** (`earnsPracticeChest`): which finished practices give one. Chests
 * themselves are only ever earned, given and opened on the server; the device
 * only counts the ones its queued practice will be given.
 */

/** Used until the server has told us its rules — the server's own defaults. */
export const DEFAULT_RULES: GardenRules = {
  bamboo_per_point: 10,
  refund_ratio: 0.5,
  max_items: 120,
  min_scale: 0.4,
  max_scale: 2.5,
  idle_hours: 48,
  recovery_sessions: 3,
  drop_rates: { common: 0.6, rare: 0.27, epic: 0.1, legendary: 0.03 },
  streak_days: 7,
  streak_perfect: 1,
  streak_half_sessions: 3,
  streak_half_ratio: 0.5,
  streak_min_questions: 5,
  combo_tiers: [
    { at: 3, multiplier: 1.5 },
    { at: 6, multiplier: 2 },
    { at: 10, multiplier: 3 },
  ],
  miss_penalty: 5,
  miss_penalty_step: 5,
  miss_penalty_max: 15,
  card_bamboo: 5,
  cards_paid_per_day: 20,
  game_bamboo_per_day: 150,
  // Unknown until the server says: chests.json is not copied to the device.
  practice_chest: null,
};

const HOUR = 3_600_000;

function clamp(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value));
}

// -- care -------------------------------------------------------------------

/** The care streak after one more finished session. Mirrors `next_streak`. */
export function nextStreak(
  lastPractisedAt: number | null,
  streak: number,
  now: number,
  rules: GardenRules,
): number {
  const gap = lastPractisedAt === null || (now - lastPractisedAt) / HOUR >= rules.idle_hours;
  return gap ? 1 : Math.min(rules.recovery_sessions, streak + 1);
}

/** Mirrors `_health`: one 0–1 number that drives how drained the colours are. */
export function health(
  stage: CareStage,
  idle: number,
  limit: number,
  streak: number,
  target: number,
): number {
  if (stage === 'thriving') return 1;
  if (stage === 'recovering') return 0.45 + 0.55 * (target ? streak / target : 1);
  if (stage === 'wilting') return clamp(0.75 - 0.4 * ((idle - limit) / limit), 0.35, 0.75);
  return clamp(0.35 - 0.2 * ((idle - limit * 2) / (limit * 2)), 0.15, 0.35);
}

/** Mirrors `care_for`: how the garden is doing, from two numbers and a clock. */
export function careFor(
  lastPractisedAt: number | null,
  streak: number,
  now: number,
  rules: GardenRules,
): GardenCare {
  const limit = rules.idle_hours;
  const target = rules.recovery_sessions;
  const idle = lastPractisedAt === null ? 0 : Math.max(0, (now - lastPractisedAt) / HOUR);
  const toRecover = Math.max(0, target - streak);

  const stage: CareStage =
    idle >= limit * 2 ? 'wilted' : idle >= limit ? 'wilting' : toRecover > 0 ? 'recovering' : 'thriving';

  return {
    stage,
    health: health(stage, idle, limit, streak, target),
    idle_hours: Math.round(idle * 10) / 10,
    sessions_to_recover: toRecover,
    last_practised_at: lastPractisedAt === null ? null : new Date(lastPractisedAt).toISOString(),
  };
}

/**
 * The streak the server holds, recovered from what it sends. The response does
 * not carry the streak itself, but it saturates at the target and
 * `sessions_to_recover` is `target - streak`, so the two are the same thing.
 */
export function streakOf(care: GardenCare, rules: GardenRules): number {
  return Math.max(0, rules.recovery_sessions - care.sessions_to_recover);
}

// -- replaying the queue ----------------------------------------------------

/** What the queue adds up to, for the header and the results screen. */
export type PendingSummary = {
  /** Bamboo from practice that has not synced yet (the device's estimate). */
  earned: number;
  practices: number;
  gardenChanges: number;
  /** Practice chests that practice will be given once it syncs. */
  chests: number;
};

/**
 * A temporary id for an item placed offline. Negative, so it can never collide
 * with a server id, and derived from the item's client id so it stays the same
 * every time the queue is replayed.
 */
export function localItemId(clientId: string): number {
  let hash = 0;
  for (let i = 0; i < clientId.length; i += 1) hash = (hash * 31 + clientId.charCodeAt(i)) | 0;
  return -(Math.abs(hash) + 1);
}

/** How a queued operation names an item: by client id if it has one. */
export function itemRef(item: GardenItem): { id: number } | { client_id: string } {
  return item.client_id ? { client_id: item.client_id } : { id: item.id };
}

function findItem(items: GardenItem[], ref: unknown): GardenItem | undefined {
  const named = ref as { id?: number; client_id?: string } | undefined;
  if (!named) return undefined;
  if (named.client_id) return items.find((item) => item.client_id === named.client_id);
  return items.find((item) => item.id === named.id);
}

function topZ(items: GardenItem[]): number {
  return items.reduce((top, item) => Math.max(top, item.z), 0);
}

/** Why the device refused an action before it was queued. */
export type GardenRefusal = 'notInShop' | 'tooPoor' | 'full' | 'missing' | 'notOwned';

/** The inventory with `delta` more (or fewer) of one item; zeros are dropped. */
function withOwned(
  inventory: Record<string, number> | undefined,
  plantId: string,
  delta: number,
): Record<string, number> {
  const next = { ...(inventory ?? {}) };
  const count = Math.max(0, (next[plantId] ?? 0) + delta);
  if (count > 0) next[plantId] = count;
  else delete next[plantId];
  return next;
}

/** What taking an item out gives back: itself if it came from the inventory, else part of its price. */
function takeBack(
  garden: GardenState,
  item: GardenItem,
  shop: Map<string, Plant>,
  rules: GardenRules,
): GardenState {
  if (item.from_inventory) {
    return { ...garden, inventory: withOwned(garden.inventory, item.plant_id, 1) };
  }
  const refund = Math.floor((shop.get(item.plant_id)?.cost ?? 0) * rules.refund_ratio);
  return { ...garden, bamboo: garden.bamboo + refund };
}

/**
 * Apply one garden operation to a garden, the way `GardenService` would.
 * Returns the new garden, or the reason it would be refused.
 */
export function applyGardenOp(
  garden: GardenState,
  op: OutboxOp,
  shop: Map<string, Plant>,
  rules: GardenRules,
): GardenState | GardenRefusal {
  const items = garden.items;

  switch (op.kind) {
    case 'garden.place': {
      const plant = shop.get(String(op.plant_id));
      if (!plant) return 'notInShop';
      if (items.length >= rules.max_items) return 'full';
      const owned = Boolean(op.from_inventory);
      if (owned && (garden.inventory?.[plant.id] ?? 0) <= 0) return 'notOwned';
      if (!owned && garden.bamboo < plant.cost) return 'tooPoor';
      const clientId = String(op.client_item_id);
      const placed: GardenItem = {
        id: localItemId(clientId),
        client_id: clientId,
        plant_id: plant.id,
        x: clamp(Number(op.x), 0, 1),
        y: clamp(Number(op.y), 0, 1),
        scale: clamp(op.scale == null ? 1 : Number(op.scale), rules.min_scale, rules.max_scale),
        z: topZ(items) + 1,
        planted_at: op.created_at,
        from_inventory: owned,
      };
      return owned
        ? { ...garden, inventory: withOwned(garden.inventory, plant.id, -1), items: [...items, placed] }
        : { ...garden, bamboo: garden.bamboo - plant.cost, items: [...items, placed] };
    }
    case 'garden.update': {
      const item = findItem(items, op.item);
      if (!item) return 'missing';
      const next: GardenItem = { ...item };
      if (op.x != null) next.x = clamp(Number(op.x), 0, 1);
      if (op.y != null) next.y = clamp(Number(op.y), 0, 1);
      if (op.scale != null) next.scale = clamp(Number(op.scale), rules.min_scale, rules.max_scale);
      if (op.bring_to_front) next.z = topZ(items) + 1;
      else if (op.send_to_back) next.z = items.reduce((low, other) => Math.min(low, other.z), 0) - 1;
      return { ...garden, items: items.map((other) => (other === item ? next : other)) };
    }
    case 'garden.remove': {
      const item = findItem(items, op.item);
      if (!item) return 'missing';
      return { ...takeBack(garden, item, shop, rules), items: items.filter((other) => other !== item) };
    }
    case 'garden.clear': {
      const emptied = items.reduce((current, item) => takeBack(current, item, shop, rules), garden);
      return { ...emptied, items: [] };
    }
    case 'garden.ground':
      return { ...garden, ground: op.ground as Ground };
    default:
      return garden;
  }
}

/**
 * The garden as the learner should see it: the server's last copy with every
 * queued operation replayed on top, in order, and the care clock run forward
 * to `now`.
 *
 * An operation the device would refuse is skipped rather than failing the
 * replay — the server will refuse it too, and say why, when it syncs.
 */
export function replay(
  base: GardenState,
  queue: OutboxOp[],
  plants: Plant[],
  rules: GardenRules,
  now: number,
): { garden: GardenState; pending: PendingSummary } {
  const shop = new Map(plants.map((plant) => [plant.id, plant]));
  // An item placed through the queue keeps the id the device gave it even once
  // the server has confirmed it, so a selection on screen survives a sync.
  // Operations on it name it by client id, which the server understands.
  let garden: GardenState = {
    ...base,
    items: base.items.map((item) => (item.client_id ? { ...item, id: localItemId(item.client_id) } : item)),
  };
  let last = base.care.last_practised_at ? Date.parse(base.care.last_practised_at) : null;
  let streak = streakOf(base.care, rules);
  const pending: PendingSummary = { earned: 0, practices: 0, gardenChanges: 0, chests: 0 };

  const cards = new Map((base.streak_days ?? []).map((day) => [day.day, day.cards ?? 0]));

  for (const op of queue) {
    if (op.kind === 'practice.finished') {
      const count = Number(op.local_cards ?? 0);
      const day = dayOf(op);
      const before = (day && cards.get(day)) || 0;
      if (count > 0 && day) cards.set(day, before + count);
      if (count > 0 && rules.practice_chest && cardsCompleteDay(before, count, rules)) pending.chests += 1;
      if (
        op.local_score != null &&
        op.local_max_score != null &&
        earnsPracticeChest(Number(op.local_score), Number(op.local_max_score), rules)
      ) {
        pending.chests += 1;
      }
      // Negative after a bad session; the balance stops at zero, as on the
      // server, so a purchase queued after it is refused the same way there.
      const earned = count > 0 ? cardsPayout(before, count, rules) : Number(op.local_bamboo ?? 0);
      garden = { ...garden, bamboo: Math.max(0, garden.bamboo + earned) };
      pending.earned += earned;
      pending.practices += 1;
      // The server only moves the care clock forward; so does this.
      const at = Date.parse(String(op.completed_at));
      if (!Number.isNaN(at) && (last === null || at >= last)) {
        streak = nextStreak(last, streak, at, rules);
        last = at;
      }
      continue;
    }
    if (!op.kind.startsWith('garden.')) continue;
    const next = applyGardenOp(garden, op, shop, rules);
    if (typeof next !== 'string') {
      garden = next;
      pending.gardenChanges += 1;
    }
  }

  garden = {
    ...garden,
    // Back to front, the order the scene is painted in — as the server sends it.
    items: [...garden.items].sort((a, b) => a.z - b.z || a.id - b.id),
    care: careFor(last, streak, now, rules),
  };
  return { garden, pending };
}

// -- the streak -------------------------------------------------------------

const DAY = 86_400_000;

/** A local date as YYYY-MM-DD: the UTC date of the moment shifted by the offset. */
export function localDay(at: number, utcOffsetMinutes: number): string {
  return new Date(at + utcOffsetMinutes * 60_000).toISOString().slice(0, 10);
}

/** Today on this device, as the server will count a practice finished now. */
export function today(now = Date.now()): string {
  return localDay(now, -new Date(now).getTimezoneOffset());
}

function shiftDay(day: string, by: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + by * DAY).toISOString().slice(0, 10);
}

/**
 * How one finished practice counts towards its day: `[perfect, qualifying]`,
 * or `null` when it is too short to count. Mirrors `classify_practice`.
 */
export function classifyPractice(
  score: number,
  maxScore: number,
  rules: GardenRules,
): [boolean, boolean] | null {
  if (maxScore <= 0 || maxScore < rules.streak_min_questions) return null;
  return [score >= maxScore - 1e-9, score / maxScore >= rules.streak_half_ratio - 1e-9];
}

/**
 * Whether one finished practice earns the practice chest: long enough to count
 * towards the streak, and at least the chest's `min_ratio` of the points.
 * Mirrors `earns_practice_chest`; false when no chest is given for practice.
 */
export function earnsPracticeChest(score: number, maxScore: number, rules: GardenRules): boolean {
  const chest = rules.practice_chest;
  if (!chest || maxScore <= 0 || maxScore < rules.streak_min_questions) return false;
  return score / maxScore >= chest.min_ratio - 1e-9;
}

/** Whether a day's practices are enough for it to count. Mirrors `day_complete`. */
export function dayComplete(perfect: number, qualifying: number, rules: GardenRules): boolean {
  return perfect >= rules.streak_perfect || qualifying >= rules.streak_half_sessions;
}

/** Whether these flash cards are the ones that make it enough for the day. Mirrors `cards_complete_day`. */
export function cardsCompleteDay(before: number, count: number, rules: GardenRules): boolean {
  const enough = Math.max(1, rules.streak_min_questions);
  return before < enough && before + count >= enough;
}

/** A finished practice still in the queue, on the learner's local day: points, or flash cards rated. */
export type QueuedPractice = { day: string; score: number; max_score: number; cards?: number };

/** The learner's local day a queued practice was finished on. */
function dayOf(op: OutboxOp): string | null {
  const at = Date.parse(String(op.completed_at));
  return Number.isNaN(at) ? null : localDay(at, Number(op.utc_offset_minutes ?? 0));
}

/** The queue's practices, for `streakView`. Older entries without a score are skipped. */
export function queuedPractices(queue: OutboxOp[]): QueuedPractice[] {
  const found: QueuedPractice[] = [];
  for (const op of queue) {
    if (op.kind !== 'practice.finished') continue;
    const day = dayOf(op);
    if (day === null) continue;
    if (op.local_cards) found.push({ day, score: 0, max_score: 0, cards: Number(op.local_cards) });
    if (op.local_score == null || op.local_max_score == null) continue;
    found.push({
      day,
      score: Number(op.local_score),
      max_score: Number(op.local_max_score),
    });
  }
  return found;
}

export type StreakView = {
  /** Complete days in a row, ending today if today is done, else yesterday. */
  run: number;
  todayComplete: boolean;
  todayPerfect: number;
  todayQualifying: number;
  /** Flash cards rated today, which decide what more of them pay. */
  todayCards: number;
  /** Slots of the current week filled, 0 to `streak_days`. */
  filled: number;
};

/**
 * The streak as the learner should see it now: the server's days with the
 * queued practice added. Today still being open does not break the run —
 * only a whole day missed does.
 */
export function streakView(
  days: StreakDay[],
  queued: QueuedPractice[],
  todayDay: string,
  rules: GardenRules,
): StreakView {
  const none = { perfect: 0, qualifying: 0, cards: 0 };
  const counts = new Map<string, typeof none>();
  for (const { day, perfect, qualifying, cards = 0 } of days) counts.set(day, { perfect, qualifying, cards });
  for (const practice of queued) {
    const entry = counts.get(practice.day) ?? none;
    const cards = practice.cards ?? 0;
    const kind = cards > 0
      ? cardsCompleteDay(entry.cards, cards, rules) && [true, true]
      : classifyPractice(practice.score, practice.max_score, rules);
    if (!kind) {
      counts.set(practice.day, { ...entry, cards: entry.cards + cards });
      continue;
    }
    counts.set(practice.day, {
      cards: entry.cards + cards,
      perfect: entry.perfect + (kind[0] ? 1 : 0),
      qualifying: entry.qualifying + (kind[1] ? 1 : 0),
    });
  }
  const complete = (day: string) => {
    const entry = counts.get(day);
    return entry ? dayComplete(entry.perfect, entry.qualifying, rules) : false;
  };

  const todayEntry = counts.get(todayDay) ?? none;
  const todayComplete = complete(todayDay);
  let run = 0;
  let cursor = todayComplete ? todayDay : shiftDay(todayDay, -1);
  while (complete(cursor)) {
    run += 1;
    cursor = shiftDay(cursor, -1);
  }
  const length = Math.max(1, rules.streak_days);
  // A finished week shows full on the day it was finished, then starts over.
  const filled = run > 0 && run % length === 0 ? (todayComplete ? length : 0) : run % length;
  return {
    run,
    todayComplete,
    todayPerfect: todayEntry.perfect,
    todayQualifying: todayEntry.qualifying,
    todayCards: todayEntry.cards,
    filled,
  };
}
