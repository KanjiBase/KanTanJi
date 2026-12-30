import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { fetchCollection } from '../api/cards';
import { ApiError } from '../api/client';
import * as gardenApi from '../api/garden';
import { useI18n } from '../i18n';
import { cachedGarden, cachedShop, GARDEN_KEY, type Shop } from '../offline/cache';
import {
  applyGardenOp,
  DEFAULT_RULES,
  itemRef,
  queuedPractices,
  replay,
  streakView,
  today,
  type GardenRefusal,
  type PendingSummary,
  type StreakView,
} from '../offline/garden';
import { storeOf } from '../offline/db';
import { enqueue, newId, pending, type OutboxOp } from '../offline/outbox';
import * as storage from '../offline/storage';
import type { GardenRules, GardenState, Ground, Plant } from '../types';
import { useAuth } from './AuthContext';
import { useNetwork } from './NetworkContext';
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
  /** The streak towards the next chest, queued practice included. */
  streak: StreakView;
  /** Streak chests ready to open, and the items on the shelf (by plant id). */
  chests: number;
  /**
   * Chests of other kinds given and ready to open, by chest id: the server's
   * count, which is what can be opened. Practice still in the queue adds
   * `pending.chests` more once it syncs.
   */
  ownedChests: Record<string, number>;
  inventory: Record<string, number>;
  plantById: (plantId: string) => Plant | undefined;
  refresh: () => Promise<void>;
  /**
   * Buy something — or take one off the shelf, for free — and drop it in the
   * scene. `x`/`y` are fractions, 0–1.
   */
  place: (
    plantId: string,
    x: number,
    y: number,
    options?: { scale?: number; fromInventory?: boolean },
  ) => Promise<void>;
  /**
   * Open a chest, on the server: an earned (streak) one without `chestId`;
   * otherwise one of that kind, one you were given (`owned`) or one bought
   * with bamboo. Null when it could not be opened (the error says why).
   */
  openChest: (chestId?: string, owned?: boolean) => Promise<gardenApi.OpenedChest | null>;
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

const NO_PENDING: PendingSummary = { earned: 0, practices: 0, gardenChanges: 0, chests: 0 };
const NO_CHESTS: Record<string, number> = {};
const NO_STREAK: StreakView = { run: 0, todayComplete: false, todayPerfect: 0, todayQualifying: 0, todayCards: 0, filled: 0 };
/** The care clock is re-read this often, so a garden left open still wilts. */
const TICK = 60_000;

const GardenContext = createContext<GardenValue | null>(null);

const REFUSAL_KEYS = {
  notInShop: 'garden.refusedNotInShop',
  tooPoor: 'garden.refusedTooPoor',
  full: 'garden.refusedFull',
  missing: 'garden.refusedMissing',
  notOwned: 'garden.refusedNotOwned',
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
  const { isAuthenticated, user } = useAuth();
  const userId = user?.id ?? null;
  const { version, requestSync } = useSync();
  const { isOnline } = useNetwork();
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
  // Rules cached before a field existed get that field's default.
  const rules = useMemo<GardenRules>(() => ({ ...DEFAULT_RULES, ...(shop?.rules ?? {}) }), [shop]);

  const view = useMemo(
    () => (base ? replay(base, queue, plants, rules, now) : null),
    [base, queue, plants, rules, now],
  );
  const garden = view?.garden ?? null;

  const streak = useMemo(
    () =>
      base
        ? streakView(base.streak_days ?? [], queuedPractices(queue), today(now), rules)
        : NO_STREAK,
    [base, queue, now, rules],
  );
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
    async (
      plantId: string,
      x: number,
      y: number,
      { scale, fromInventory = false }: { scale?: number; fromInventory?: boolean } = {},
    ) => {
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
        from_inventory: fromInventory,
      });
    },
    [change, t],
  );

  const openChest = useCallback(async (chestId?: string, owned = false) => {
    setError(null);
    if (!isOnline) {
      setError(t('streak.chestNeedsConnection'));
      return null;
    }
    try {
      const opened = await gardenApi.openChest(chestId, owned);
      // The server's garden is the new base; anything still queued replays on top.
      setBase(opened.garden);
      // New cards: bring the collection's offline copy up to date as well.
      if (opened.cards?.length) void fetchCollection().catch(() => undefined);
      return opened;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      return null;
    }
  }, [isOnline, t]);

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
    // A test handed in by somebody who has signed out since is not this one's.
    const store = userId ? storeOf(userId) : null;
    if (!store) return;
    // The server's balance is a base value: queued changes still replay on top.
    setBase((current) => {
      if (!current) return current;
      const next = { ...current, bamboo };
      void storage.write(GARDEN_KEY, next, null, store);
      return next;
    });
  }, [userId]);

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
      streak,
      chests: base?.chests ?? 0,
      ownedChests: base?.owned_chests ?? NO_CHESTS,
      inventory: garden?.inventory ?? {},
      plantById,
      refresh: load,
      place,
      openChest,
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
      streak,
      base,
      plantById,
      load,
      place,
      openChest,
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
