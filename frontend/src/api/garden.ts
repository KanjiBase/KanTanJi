import { GARDEN_KEY, SHOP_KEY, type Shop } from '../offline/cache';
import { cached } from '../offline/cached';
import * as storage from '../offline/storage';
import type { GardenRules, GardenState, Ground, Plant, Rarity } from '../types';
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

export type OpenedChest = { plant: Plant; rarity: Rarity; garden: GardenState };

/**
 * Open one chest. Rolled on the server, so it needs a connection; the garden
 * it answers with is written through to the local copy.
 */
export async function openChest(): Promise<OpenedChest> {
  const opened = await apiRequest<OpenedChest>('/garden/chests/open', { method: 'POST' });
  await storage.write(GARDEN_KEY, opened.garden);
  return opened;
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
