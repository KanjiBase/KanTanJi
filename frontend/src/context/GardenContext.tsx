import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { ApiError } from '../api/client';
import * as gardenApi from '../api/garden';
import { useI18n } from '../i18n';
import { cachedGarden, cachedShop, GARDEN_KEY, type Shop } from '../offline/cache';
import {
  applyGardenOp,
  DEFAULT_RULES,
  itemRef,
  replay,
  type GardenRefusal,
  type PendingSummary,
} from '../offline/garden';
import { enqueue, newId, pending, type OutboxOp } from '../offline/outbox';
import * as storage from '../offline/storage';
import type { GardenRules, GardenState, Ground, Plant } from '../types';
import { useAuth } from './AuthContext';
import { useSync } from './SyncContext';

type GardenValue = {
  garden: GardenState | null;
  shop: Plant[];
  rules: GardenRules;
  isLoading: boolean;
  error: string | null;
  bamboo: number;
  /** What the queue adds up to: unsynced practice and garden changes. */
  pending: PendingSummary;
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
  /** A balance the server just reported (a test hand-in), to keep the header true. */
  syncBalance: (bamboo: number) => void;
  dismissError: () => void;
};

const NO_PENDING: PendingSummary = { earned: 0, practices: 0, gardenChanges: 0 };
/** The care clock is re-read this often, so a garden left open still wilts. */
const TICK = 60_000;

const GardenContext = createContext<GardenValue | null>(null);

const REFUSAL_KEYS = {
  notInShop: 'garden.refusedNotInShop',
  tooPoor: 'garden.refusedTooPoor',
  full: 'garden.refusedFull',
  missing: 'garden.refusedMissing',
} as const satisfies Record<GardenRefusal, string>;

/**
 * The garden, local-first.
 *
 * What the learner sees is the server's last copy with the outbox replayed on
 * top (see `offline/garden.ts`): every purchase or move is queued and drawn at
 * once, and handed in by the next sync. Nothing here waits for the network, so
 * the garden behaves the same on a train as at home. The server's answer, when
 * it comes, replaces the base copy — so whatever it refused simply disappears,
 * and `SyncContext` tells the learner why.
 */
export function GardenProvider({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth();
  const { version, requestSync } = useSync();
  const { t } = useI18n();

  const [base, setBase] = useState<GardenState | null>(null);
  const [shop, setShop] = useState<Shop | null>(null);
  const [queue, setQueue] = useState<OutboxOp[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const readLocal = useCallback(async () => {
    const [garden, catalogue, queued] = await Promise.all([cachedGarden(), cachedShop(), pending()]);
    setBase(garden);
    setShop(catalogue);
    setQueue(queued);
    setNow(Date.now());
    return garden !== null && catalogue !== null;
  }, []);

  /** Refresh from the server when it can be reached; otherwise use the local copies. */
  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      // Both write through to the local store, and fall back to it offline.
      await Promise.all([gardenApi.fetchGarden(), gardenApi.fetchShop()]);
    } catch (err) {
      if (!(await readLocal())) {
        setError(err instanceof ApiError ? err.message : t('garden.loadFailed'));
      }
    } finally {
      await readLocal();
      setIsLoading(false);
    }
  }, [readLocal, t]);

  // The garden belongs to an account, so guests simply have none.
  useEffect(() => {
    if (!isAuthenticated) {
      setBase(null);
      setShop(null);
      setQueue([]);
      setError(null);
      return;
    }
    void load();
  }, [isAuthenticated, load]);

  // A sync finished or the queue changed: read the local copies again.
  useEffect(() => {
    if (isAuthenticated) void readLocal();
  }, [version, isAuthenticated, readLocal]);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), TICK);
    return () => clearInterval(timer);
  }, []);

  const plants = shop?.plants ?? [];
  const rules = shop?.rules ?? DEFAULT_RULES;

  const view = useMemo(
    () => (base ? replay(base, queue, plants, rules, now) : null),
    [base, queue, plants, rules, now],
  );
  const garden = view?.garden ?? null;

  /**
   * Queue a change, after checking it the way the server will. A change the
   * server would refuse is refused here instead, before it is queued — so the
   * learner hears "not enough bamboo" now, not after the next sync.
   */
  const change = useCallback(
    async (kind: string, fields: Record<string, unknown>) => {
      setError(null);
      if (!garden) return;
      const preview: OutboxOp = { ...fields, kind, op_id: 'preview', created_at: new Date().toISOString() };
      const outcome = applyGardenOp(garden, preview, new Map(plants.map((p) => [p.id, p])), rules);
      if (typeof outcome === 'string') {
        setError(t(REFUSAL_KEYS[outcome]));
        return;
      }
      try {
        const op = await enqueue(kind, fields);
        // Drawn straight away; the store has it too, for the next read.
        setQueue((current) => [...current, op]);
        requestSync();
      } catch {
        setError(t('common.unknownError'));
      }
    },
    [garden, plants, rules, requestSync, t],
  );

  const finite = (value: number) => Number.isFinite(value);

  const place = useCallback(
    async (plantId: string, x: number, y: number, scale?: number) => {
      // `JSON.stringify(NaN)` is "null" — refuse it here, by name, rather
      // than have the server reject a mystery null later.
      if (!finite(x) || !finite(y) || (scale !== undefined && !finite(scale))) {
        setError(t('common.unknownError'));
        return;
      }
      await change('garden.place', {
        client_item_id: newId(),
        plant_id: plantId,
        x,
        y,
        scale: scale ?? null,
      });
    },
    [change, t],
  );

  const find = useCallback((itemId: number) => garden?.items.find((item) => item.id === itemId), [garden]);

  const move = useCallback(
    async (itemId: number, x: number, y: number) => {
      const item = find(itemId);
      if (!item || !finite(x) || !finite(y)) return;
      await change('garden.update', { item: itemRef(item), x, y });
    },
    [change, find],
  );

  const resize = useCallback(
    async (itemId: number, scale: number) => {
      const item = find(itemId);
      if (!item || !finite(scale)) return;
      await change('garden.update', { item: itemRef(item), scale });
    },
    [change, find],
  );

  const restack = useCallback(
    async (itemId: number, direction: 'front' | 'back') => {
      const item = find(itemId);
      if (!item) return;
      await change('garden.update', {
        item: itemRef(item),
        bring_to_front: direction === 'front',
        send_to_back: direction === 'back',
      });
    },
    [change, find],
  );

  const remove = useCallback(
    async (itemId: number) => {
      const item = find(itemId);
      if (!item) return;
      await change('garden.remove', { item: itemRef(item) });
    },
    [change, find],
  );

  const clearAll = useCallback(() => change('garden.clear', {}), [change]);

  const chooseGround = useCallback((ground: Ground) => change('garden.ground', { ground }), [change]);

  const syncBalance = useCallback((bamboo: number) => {
    // The server's balance is a base value: queued changes still replay on top.
    setBase((current) => {
      if (!current) return current;
      const next = { ...current, bamboo };
      void storage.write(GARDEN_KEY, next);
      return next;
    });
  }, []);

  const plantById = useCallback(
    (plantId: string) => plants.find((item) => item.id === plantId),
    [plants],
  );

  const value = useMemo<GardenValue>(
    () => ({
      garden,
      shop: plants,
      rules,
      isLoading,
      error,
      bamboo: garden?.bamboo ?? 0,
      pending: view?.pending ?? NO_PENDING,
      plantById,
      refresh: load,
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
      plants,
      rules,
      isLoading,
      error,
      view,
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
