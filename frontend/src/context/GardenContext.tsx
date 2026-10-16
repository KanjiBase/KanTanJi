import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { ApiError } from '../api/client';
import * as gardenApi from '../api/garden';
import type { GardenState, Ground, Plant } from '../types';
import { useAuth } from './AuthContext';

type GardenValue = {
  garden: GardenState | null;
  shop: Plant[];
  isLoading: boolean;
  error: string | null;
  bamboo: number;
  plantById: (plantId: string) => Plant | undefined;
  refresh: () => Promise<void>;
  /** Buy something and drop it in the scene. `x`/`y` are fractions, 0–1. */
  place: (plantId: string, x: number, y: number, scale?: number) => Promise<void>;
  move: (itemId: number, x: number, y: number) => Promise<void>;
  resize: (itemId: number, scale: number) => Promise<void>;
  restack: (itemId: number, direction: 'front' | 'back') => Promise<void>;
  remove: (itemId: number) => Promise<void>;
  clearAll: () => Promise<void>;
  chooseGround: (ground: Ground) => Promise<void>;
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

  const place = useCallback(
    (plantId: string, x: number, y: number, scale?: number) =>
      runAction(() => gardenApi.placeItem(plantId, x, y, scale)),
    [runAction],
  );

  const move = useCallback(
    (itemId: number, x: number, y: number) =>
      runAction(() => gardenApi.updateItem(itemId, { x, y })),
    [runAction],
  );

  const resize = useCallback(
    (itemId: number, scale: number) => runAction(() => gardenApi.updateItem(itemId, { scale })),
    [runAction],
  );

  const restack = useCallback(
    (itemId: number, direction: 'front' | 'back') =>
      runAction(() =>
        gardenApi.updateItem(itemId, {
          bringToFront: direction === 'front',
          sendToBack: direction === 'back',
        }),
      ),
    [runAction],
  );

  const remove = useCallback(
    (itemId: number) => runAction(() => gardenApi.removeItem(itemId)),
    [runAction],
  );

  const clearAll = useCallback(() => runAction(() => gardenApi.clearGarden()), [runAction]);

  const chooseGround = useCallback(
    (ground: Ground) => runAction(() => gardenApi.setGround(ground)),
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
      place,
      move,
      resize,
      restack,
      remove,
      clearAll,
      chooseGround,
      syncBalance,
      dismissError: () => setError(null),
    }),
    [
      garden,
      shop,
      isLoading,
      error,
      plantById,
      load,
      place,
      move,
      resize,
      restack,
      remove,
      clearAll,
      chooseGround,
      syncBalance,
    ],
  );

  return <GardenContext.Provider value={value}>{children}</GardenContext.Provider>;
}

export function useGarden(): GardenValue {
  const value = useContext(GardenContext);
  if (!value) throw new Error('useGarden must be used inside a GardenProvider');
  return value;
}
