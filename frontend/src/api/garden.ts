import type { GardenState, Ground, Plant } from '../types';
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

export function fetchGarden(signal?: AbortSignal): Promise<GardenState> {
  return apiRequest<GardenState>('/garden', { signal });
}

export async function fetchShop(signal?: AbortSignal): Promise<Plant[]> {
  const response = await apiRequest<{ plants: Plant[] }>('/garden/shop', { signal });
  return response.plants;
}

/** Buy something and drop it at a point in the scene. `x`/`y` are 0–1. */
export function placeItem(
  plantId: string,
  x: number,
  y: number,
  scale?: number,
): Promise<GardenState> {
  return apiRequest<GardenState>('/garden/items', {
    method: 'POST',
    body: {
      plant_id: plantId,
      x: number(x, 'x'),
      y: number(y, 'y'),
      scale: optionalNumber(scale, 'scale'),
    },
  });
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
