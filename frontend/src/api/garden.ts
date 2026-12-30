import { CHESTS_KEY, GARDEN_KEY, SHOP_KEY, type Shop } from '../offline/cache';
import { cached } from '../offline/cached';
import * as storage from '../offline/storage';
import type { GardenRules, GardenState, Ground, Plant, Rarity } from '../types';
import type { CardDrop } from './cards';
import { apiRequest } from './client';

/**
 * Refuses to put a non-finite number on the wire.
 *
 * `JSON.stringify(NaN)` is `"null"` — silently. Send that to a FastAPI float
 * field and the only clue is "Input should be a valid number", a long way from
 * whichever divide-by-undefined actually produced it. Failing here instead names
 * the field and the value.
 */
function number(value: number, field: string): number {
  if (!Number.isFinite(value)) {
    throw new Error(`Garden: ${field} must be a finite number, got ${value}.`);
  }
  return value;
}

function optionalNumber(value: number | undefined, field: string): number | null {
  return value === undefined ? null : number(value, field);
}

/** The garden as the server last saw it. Written through to the local copy. */
export function fetchGarden(signal?: AbortSignal): Promise<GardenState> {
  return cached(GARDEN_KEY, () => apiRequest<GardenState>('/garden', { signal }));
}

/**
 * The catalogue and the rules it is sold under — prices, refunds and the care
 * clock — which the device needs to run the garden offline.
 */
export function fetchShop(signal?: AbortSignal): Promise<Shop> {
  return cached(SHOP_KEY, async () => {
    const response = await apiRequest<{ plants: Plant[]; rules?: GardenRules | null }>(
      '/garden/shop',
      { signal },
    );
    return { plants: response.plants, rules: response.rules ?? null };
  });
}

/**
 * Buy something — or take one from the inventory, for free — and drop it at a
 * point in the scene. `x`/`y` are 0–1.
 */
export function placeItem(
  plantId: string,
  x: number,
  y: number,
  scale?: number,
  fromInventory = false,
): Promise<GardenState> {
  return apiRequest<GardenState>('/garden/items', {
    method: 'POST',
    body: {
      plant_id: plantId,
      x: number(x, 'x'),
      y: number(y, 'y'),
      scale: optionalNumber(scale, 'scale'),
      from_inventory: fromInventory,
    },
  });
}

/**
 * What came out of a chest. `plant` / `rarity` are the first garden item (null
 * when the chest drops none); `items` and `cards` are everything.
 */
export type OpenedChest = {
  chest: string;
  plant: Plant | null;
  rarity: Rarity | null;
  items: Plant[];
  cards: CardDrop[];
  garden: GardenState;
};

/** A kind of chest (`data/chests.json` on the server). */
export type ChestType = {
  id: string;
  /** Name per language. */
  name: Record<string, string>;
  /** The streak chest: opened from the ones a streak earns, never bought. */
  earned: boolean;
  /** Bamboo; null for a chest that cannot be bought. */
  cost: number | null;
  /** How many of each kind it drops: `items`, `cards`. */
  drops: { items?: number; cards?: number };
  drop_rates: Record<Rarity, number>;
  /**
   * Given for every finished practice with at least this share of the points;
   * null (or missing, from an older server) for a chest that is not.
   */
  practice_min_ratio?: number | null;
};

export type ChestList = {
  chests: ChestType[];
  /** Streak chests waiting. */
  earned: number;
  /** Chests of other kinds given and not opened, by id. Missing from an older server. */
  owned?: Record<string, number>;
  bamboo: number;
};

/** The kinds of chest. Written through, so the list can be shown offline too. */
export function listChests(signal?: AbortSignal): Promise<ChestList> {
  return cached(CHESTS_KEY, () => apiRequest<ChestList>('/garden/chests', { signal }));
}

/**
 * Open one chest: an earned (streak) one without `chestId`; otherwise one of
 * that kind, either one you were given (`owned`) or one bought with bamboo.
 * Rolled on the server, so it needs a connection; the garden it answers with is
 * written through to the local copy.
 */
export async function openChest(chestId?: string, owned = false): Promise<OpenedChest> {
  const path = chestId
    ? `/garden/chests/${encodeURIComponent(chestId)}/open${owned ? '?owned=true' : ''}`
    : '/garden/chests/open';
  const store = storage.currentStore();
  const opened = await apiRequest<OpenedChest>(path, { method: 'POST' });
  await storage.write(GARDEN_KEY, opened.garden, null, store);
  return opened;
}

/** A chest's name in the interface language, else any it has. */
export function chestName(chest: Pick<ChestType, 'id' | 'name'>, language: string): string {
  return chest.name[language] ?? chest.name.en ?? Object.values(chest.name)[0] ?? chest.id;
}

export type ItemChange = {
  x?: number;
  y?: number;
  scale?: number;
  bringToFront?: boolean;
  sendToBack?: boolean;
};

/** Move, resize or restack. Rearranging what you own costs nothing. */
export function updateItem(itemId: number, change: ItemChange): Promise<GardenState> {
  return apiRequest<GardenState>(`/garden/items/${itemId}`, {
    method: 'PATCH',
    body: {
      x: optionalNumber(change.x, 'x'),
      y: optionalNumber(change.y, 'y'),
      scale: optionalNumber(change.scale, 'scale'),
      bring_to_front: change.bringToFront ?? false,
      send_to_back: change.sendToBack ?? false,
    },
  });
}

export function removeItem(itemId: number): Promise<GardenState> {
  return apiRequest<GardenState>(`/garden/items/${itemId}`, { method: 'DELETE' });
}

/** Empties the scene and refunds everything. */
export function clearGarden(): Promise<GardenState> {
  return apiRequest<GardenState>('/garden/items', { method: 'DELETE' });
}

export function setGround(ground: Ground): Promise<GardenState> {
  return apiRequest<GardenState>('/garden/ground', { method: 'PUT', body: { ground } });
}
