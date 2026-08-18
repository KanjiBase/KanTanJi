import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { ApiError } from '../api/client';
import * as gardenApi from '../api/garden';
import type { GardenState, Plant } from '../types';
import { useAuth } from './AuthContext';

type GardenValue = {
  garden: GardenState | null;
  shop: Plant[];
  isLoading: boolean;
  error: string | null;
  bamboo: number;
  plantById: (plantId: string) => Plant | undefined;
  refresh: () => Promise<void>;
  plant: (x: number, y: number, plantId: string) => Promise<void>;
  clear: (x: number, y: number) => Promise<void>;
  /** Called by the quiz when an answer pays out, to keep the header in sync. */
  syncBalance: (bamboo: number) => void;
  dismissError: () => void;
};

const GardenContext = createContext<GardenValue | null>(null);

export function GardenProvider({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth();

  const [garden, setGarden] = useState<GardenState | null>(null);
  const [shop, setShop] = useState<Plant[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setError(null);
      try {
        const [state, plants] = await Promise.all([
          gardenApi.fetchGarden(signal),
          gardenApi.fetchShop(signal),
        ]);
        if (signal?.aborted) return;
        setGarden(state);
        setShop(plants);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : 'Could not load your garden.');
      } finally {
        if (!signal?.aborted) setIsLoading(false);
      }
    },
    [],
  );

  // The garden belongs to an account, so guests simply have none.
  useEffect(() => {
    if (!isAuthenticated) {
      setGarden(null);
      setShop([]);
      setError(null);
      return;
    }
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [isAuthenticated, load]);

  const runAction = useCallback(async (action: () => Promise<GardenState>) => {
    setError(null);
    try {
      setGarden(await action());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'That did not work.');
    }
  }, []);

  const plant = useCallback(
    (x: number, y: number, plantId: string) =>
      runAction(() => gardenApi.plantTile(x, y, plantId)),
    [runAction],
  );

  const clear = useCallback(
    (x: number, y: number) => runAction(() => gardenApi.clearTile(x, y)),
    [runAction],
  );

  const syncBalance = useCallback((bamboo: number) => {
    setGarden((current) => (current ? { ...current, bamboo } : current));
  }, []);

  const plantById = useCallback(
    (plantId: string) => shop.find((item) => item.id === plantId),
    [shop],
  );

  const value = useMemo<GardenValue>(
    () => ({
      garden,
      shop,
      isLoading,
      error,
      bamboo: garden?.bamboo ?? 0,
      plantById,
      refresh: () => load(),
      plant,
      clear,
      syncBalance,
      dismissError: () => setError(null),
    }),
    [garden, shop, isLoading, error, plantById, load, plant, clear, syncBalance],
  );

  return <GardenContext.Provider value={value}>{children}</GardenContext.Provider>;
}

export function useGarden(): GardenValue {
  const value = useContext(GardenContext);
  if (!value) throw new Error('useGarden must be used inside a GardenProvider');
  return value;
}
