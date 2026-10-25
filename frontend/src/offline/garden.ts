import type { CareStage, GardenCare, GardenItem, GardenRules, GardenState, Ground, Plant } from '../types';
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
export type GardenRefusal = 'notInShop' | 'tooPoor' | 'full' | 'missing';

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
      if (garden.bamboo < plant.cost) return 'tooPoor';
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
      };
      return { ...garden, bamboo: garden.bamboo - plant.cost, items: [...items, placed] };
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
      const refund = Math.floor((shop.get(item.plant_id)?.cost ?? 0) * rules.refund_ratio);
      return { ...garden, bamboo: garden.bamboo + refund, items: items.filter((other) => other !== item) };
    }
    case 'garden.clear': {
      const refund = items.reduce(
        (total, item) => total + Math.floor((shop.get(item.plant_id)?.cost ?? 0) * rules.refund_ratio),
        0,
      );
      return { ...garden, bamboo: garden.bamboo + refund, items: [] };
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
  const pending: PendingSummary = { earned: 0, practices: 0, gardenChanges: 0 };

  for (const op of queue) {
    if (op.kind === 'practice.finished') {
      const earned = Number(op.local_bamboo ?? 0);
      garden = { ...garden, bamboo: garden.bamboo + earned };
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
