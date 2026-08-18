import type { GardenState, Plant } from '../types';
import { apiRequest } from './client';

export function fetchGarden(signal?: AbortSignal): Promise<GardenState> {
  return apiRequest<GardenState>('/garden', { signal });
}

export async function fetchShop(signal?: AbortSignal): Promise<Plant[]> {
  const response = await apiRequest<{ plants: Plant[] }>('/garden/shop', { signal });
  return response.plants;
}

export function plantTile(x: number, y: number, plantId: string): Promise<GardenState> {
  return apiRequest<GardenState>('/garden/tiles', {
    method: 'POST',
    body: { x, y, plant_id: plantId },
  });
}

export function clearTile(x: number, y: number): Promise<GardenState> {
  return apiRequest<GardenState>(`/garden/tiles/${x}/${y}`, { method: 'DELETE' });
}
