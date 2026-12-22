import AsyncStorage from '@react-native-async-storage/async-storage';
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { AppState, Platform } from 'react-native';

import { ApiError } from '../api/client';
import { onStoreChange } from '../offline/db';
import { isWork, pending, subscribe } from '../offline/outbox';
import { lastSyncedAt as readLastSyncedAt, runSync, SyncAuthError, type SyncNotice, type SyncReport } from '../offline/sync';
import { useAuth } from './AuthContext';
import { useNetwork, type ConnectionKind } from './NetworkContext';

/**
 * When the device syncs by itself.
 *
 * - `wifi` (the default): automatically on Wi-Fi or a cable, never on mobile
 *   data — there, a sync waits for the learner to tap "Sync now".
 * - `any`: automatically on any connection.
 * - `manual`: only when asked.
 *
 * "Sync now" always works whatever the policy, as long as there is a connection.
 */
export type SyncPolicy = 'wifi' | 'any' | 'manual';

export type SyncStatus = 'idle' | 'syncing' | 'error';
export type SyncProblem = 'auth' | 'network' | 'server' | null;

type SyncValue = {
  policy: SyncPolicy;
  setPolicy: (policy: SyncPolicy) => void;
  status: SyncStatus;
  problem: SyncProblem;
  /** Changes waiting to be handed in, preferences aside. */
  pendingCount: number;
  lastSyncedAt: number | null;
  /** Whether the current connection lets a sync start by itself. */
  autoAllowed: boolean;
  /** Changes the server refused at the last syncs, with its reasons. */
  notices: SyncNotice[];
  dismissNotices: () => void;
  /** Chests earned by the syncs since the learner last looked at the garden. */
  chestsEarned: number;
  dismissChests: () => void;
  /**
   * Bumped whenever the local copies may have changed — after a sync, or when
   * the queue changes — so screens showing them know to read them again. Not
   * for preferences alone: remembering a filter must not reload the page.
   */
  version: number;
  /** Sync now, whatever the policy. Resolves with what happened, or null if it could not run. */
  syncNow: () => Promise<SyncReport | null>;
  /** Something was just queued: hand it in shortly, if the policy allows. */
  requestSync: () => void;
};

const POLICY_KEY = '@kantanji/syncPolicy';
/** Coming back to the app syncs at most this often. */
const FOREGROUND_INTERVAL = 60_000;
/** Wait this long after a change before handing it in, so a burst is one request. */
const DEBOUNCE = 2_000;

const SyncContext = createContext<SyncValue | null>(null);

/**
 * Is this a connection the policy lets sync start on by itself?
 *
 * A browser usually cannot tell Wi-Fi from mobile data (`unknown`); there it
 * counts as Wi-Fi, since that is what a laptop is almost always on, and the
 * learner can switch to Manual if it is not. A phone always knows, so
 * `unknown` there means something odd (a VPN, Bluetooth) and is treated as
 * metered to be safe.
 */
export function allowsAuto(
  policy: SyncPolicy,
  connection: ConnectionKind,
  isExpensive: boolean,
  isOnline: boolean,
): boolean {
  if (!isOnline || policy === 'manual') return false;
  if (policy === 'any') return true;
  if (connection === 'wifi') return !isExpensive;
  return connection === 'unknown' && Platform.OS === 'web' && !isExpensive;
}

export function SyncProvider({ children }: { children: React.ReactNode }) {
  const { user, isAuthenticated, isRestoring } = useAuth();
  const { isOnline, connection, isExpensive } = useNetwork();

  const [policy, setPolicyState] = useState<SyncPolicy>('wifi');
  const [status, setStatus] = useState<SyncStatus>('idle');
  const [problem, setProblem] = useState<SyncProblem>(null);
  const [pendingCount, setPendingCount] = useState(0);
  const [lastSyncedAt, setLastSyncedAt] = useState<number | null>(null);
  const [notices, setNotices] = useState<SyncNotice[]>([]);
  const [chestsEarned, setChestsEarned] = useState(0);
  const [version, setVersion] = useState(0);

  const autoAllowed = allowsAuto(policy, connection, isExpensive, isOnline);
  const signedIn = isAuthenticated;
  const userId = user?.id ?? null;
  const isStudent = user?.role === 'student';

  // The latest values, for callbacks that outlive a render (timers, AppState).
  const live = useRef({ autoAllowed, isOnline, signedIn, userId, isStudent });
  live.current = { autoAllowed, isOnline, signedIn, userId, isStudent };

  useEffect(() => {
    AsyncStorage.getItem(POLICY_KEY)
      .then((stored) => {
        if (stored === 'wifi' || stored === 'any' || stored === 'manual') setPolicyState(stored);
      })
      .catch(() => undefined);
  }, []);

  const setPolicy = useCallback((next: SyncPolicy) => {
    setPolicyState(next);
    AsyncStorage.setItem(POLICY_KEY, next).catch(() => undefined);
  }, []);

  // Pending count and "local data changed", from the queue and the active store.
  const refreshCounts = useCallback(async (quiet = false) => {
    setPendingCount((await pending()).filter(isWork).length);
    setLastSyncedAt(await readLastSyncedAt());
    if (!quiet) setVersion((current) => current + 1);
  }, []);

  useEffect(() => {
    void refreshCounts();
    const offQueue = subscribe(({ quiet }) => void refreshCounts(quiet));
    const offStore = onStoreChange(() => void refreshCounts());
    return () => {
      offQueue();
      offStore();
    };
  }, [refreshCounts]);

  const run = useCallback(
    async (pull: boolean): Promise<SyncReport | null> => {
      const { isOnline: online, userId: account, isStudent: student } = live.current;
      if (!online) return null;
      setStatus('syncing');
      let quiet = false;
      try {
        const report = await runSync({ pull, userId: account, isStudent: student });
        quiet = !report.pulled && !report.pushedWork;
        if (report.rejected.length > 0) setNotices((current) => [...current, ...report.rejected]);
        if (report.chestsAwarded > 0) setChestsEarned((current) => current + report.chestsAwarded);
        setProblem(null);
        setStatus('idle');
        return report;
      } catch (error) {
        setProblem(
          error instanceof SyncAuthError
            ? 'auth'
            : error instanceof ApiError && error.isNetworkError
              ? 'network'
              : 'server',
        );
        setStatus('error');
        return null;
      } finally {
        await refreshCounts(quiet);
      }
    },
    [refreshCounts],
  );

  // Automatic full sync whenever the connection, the policy or the account
  // makes it newly possible — this is "sync on connecting to Wi-Fi".
  const lastAuto = useRef(0);
  useEffect(() => {
    if (isRestoring || !autoAllowed) return;
    lastAuto.current = Date.now();
    void run(true);
  }, [autoAllowed, isRestoring, user?.id, run]);

  // Coming back to the app is the other natural moment, throttled.
  useEffect(() => {
    const subscription = AppState.addEventListener('change', (state) => {
      if (state !== 'active' || !live.current.autoAllowed) return;
      if (Date.now() - lastAuto.current < FOREGROUND_INTERVAL) return;
      lastAuto.current = Date.now();
      void run(true);
    });
    return () => subscription.remove();
  }, [run]);

  // A change made on the device is handed in shortly after, push only.
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const requestSync = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      timer.current = null;
      if (live.current.autoAllowed && live.current.signedIn) void run(false);
    }, DEBOUNCE);
  }, [run]);
  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const value = useMemo<SyncValue>(
    () => ({
      policy,
      setPolicy,
      status,
      problem,
      pendingCount,
      lastSyncedAt,
      autoAllowed,
      notices,
      dismissNotices: () => setNotices([]),
      chestsEarned,
      dismissChests: () => setChestsEarned(0),
      version,
      syncNow: () => run(true),
      requestSync,
    }),
    [policy, setPolicy, status, problem, pendingCount, lastSyncedAt, autoAllowed, notices, chestsEarned, version, run, requestSync],
  );

  return <SyncContext.Provider value={value}>{children}</SyncContext.Provider>;
}

export function useSync(): SyncValue {
  const value = useContext(SyncContext);
  if (!value) throw new Error('useSync must be used inside a SyncProvider');
  return value;
}
