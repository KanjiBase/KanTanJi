import NetInfo from '@react-native-community/netinfo';
import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';

import { apiRequest, setNetworkReporter } from '../api/client';

/** How often to ask an unreachable server whether it is back. */
const PROBE_INTERVAL = 15_000;

/**
 * Whether the backend is reachable.
 *
 * Two signals are combined, because they answer different questions:
 *
 * - **NetInfo** says whether the device has a network at all. It is the only
 *   thing that can tell us we are *back*, so it drives recovery.
 * - **A failed request** says whether *our* backend is reachable, which is not
 *   the same thing — the phone can have full signal while the server is down or
 *   the LAN address has changed. Any request that fails this way flips us
 *   offline immediately rather than waiting for a radio-level signal that may
 *   never come.
 */
/**
 * What kind of connection the device is on, reduced to what sync policy needs.
 *
 * `unknown` is common in a browser: only Chrome on Android reports whether it
 * is on Wi-Fi or mobile data, so the sync policy decides what to make of it.
 */
export type ConnectionKind = 'wifi' | 'cellular' | 'unknown' | 'none';

export type NetworkValue = {
  isOnline: boolean;
  connection: ConnectionKind;
  /** The OS says data costs money here (a metered or mobile connection). */
  isExpensive: boolean;
  /** True only when the user pinned it offline themselves. */
  isForcedOffline: boolean;
  lastOnlineAt: number | null;
  /** Pin the app offline regardless of the real connection, for testing. */
  setForcedOffline: (value: boolean) => void;
};

const NetworkContext = createContext<NetworkValue | null>(null);

export function NetworkProvider({ children }: { children: React.ReactNode }) {
  const [hasNetwork, setHasNetwork] = useState(true);
  const [backendReachable, setBackendReachable] = useState(true);
  const [isForcedOffline, setForcedOffline] = useState(false);
  const [lastOnlineAt, setLastOnlineAt] = useState<number | null>(null);
  const [connection, setConnection] = useState<ConnectionKind>('unknown');
  const [isExpensive, setIsExpensive] = useState(false);

  // Radio-level connectivity.
  useEffect(() => {
    const unsubscribe = NetInfo.addEventListener((state) => {
      // `isInternetReachable` is null while it is still being determined, which
      // must not read as "offline" — only an explicit false counts.
      const connected = state.isConnected !== false && state.isInternetReachable !== false;
      setHasNetwork(connected);
      setConnection(
        !connected
          ? 'none'
          : state.type === 'wifi' || state.type === 'ethernet'
            ? 'wifi'
            : state.type === 'cellular'
              ? 'cellular'
              : 'unknown',
      );
      setIsExpensive(Boolean((state.details as { isConnectionExpensive?: boolean } | null)?.isConnectionExpensive));
      // Regaining a network is the moment to retry the backend.
      if (connected) setBackendReachable(true);
    });
    return () => unsubscribe();
  }, []);

  // Request-level reachability, reported by the API client.
  useEffect(() => {
    setNetworkReporter({
      onNetworkFailure: () => setBackendReachable(false),
      onSuccess: () => setBackendReachable(true),
    });
    return () => setNetworkReporter(null);
  }, []);

  // The server went away while the network stayed up — a restart, a deploy,
  // a laptop's backend asleep. NetInfo will never report a change for that,
  // so ask the server itself, every so often, until it answers. The answer
  // goes through the API client like any request, and its success is what
  // flips us back online.
  useEffect(() => {
    if (!hasNetwork || backendReachable || isForcedOffline) return;
    const probe = setInterval(() => {
      apiRequest('/health').catch(() => undefined);
    }, PROBE_INTERVAL);
    return () => clearInterval(probe);
  }, [hasNetwork, backendReachable, isForcedOffline]);

  const isOnline = hasNetwork && backendReachable && !isForcedOffline;

  useEffect(() => {
    if (isOnline) setLastOnlineAt(Date.now());
  }, [isOnline]);

  const value = useMemo<NetworkValue>(
    () => ({
      isOnline,
      connection,
      isExpensive,
      isForcedOffline,
      lastOnlineAt,
      setForcedOffline: (next: boolean) => {
        setForcedOffline(next);
        // Coming off the pin should retry rather than stay stuck on a stale
        // failure from before.
        if (!next) setBackendReachable(true);
      },
    }),
    [isOnline, connection, isExpensive, isForcedOffline, lastOnlineAt],
  );

  return <NetworkContext.Provider value={value}>{children}</NetworkContext.Provider>;
}

/** Assumes online when used outside the provider, so components still render. */
export function useNetwork(): NetworkValue {
  return (
    useContext(NetworkContext) ?? {
      isOnline: true,
      connection: 'unknown',
      isExpensive: false,
      isForcedOffline: false,
      lastOnlineAt: null,
      setForcedOffline: () => undefined,
    }
  );
}

/** Convenience for the common `const offline = useOffline()` check. */
export function useOffline(): boolean {
  return !useNetwork().isOnline;
}
