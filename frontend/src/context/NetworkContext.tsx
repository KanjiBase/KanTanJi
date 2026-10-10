import NetInfo from '@react-native-community/netinfo';
import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';

import { setNetworkReporter } from '../api/client';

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
export type NetworkValue = {
  isOnline: boolean;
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

  // Radio-level connectivity.
  useEffect(() => {
    const unsubscribe = NetInfo.addEventListener((state) => {
      // `isInternetReachable` is null while it is still being determined, which
      // must not read as "offline" — only an explicit false counts.
      const connected = state.isConnected !== false && state.isInternetReachable !== false;
      setHasNetwork(connected);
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

  const isOnline = hasNetwork && backendReachable && !isForcedOffline;

  useEffect(() => {
    if (isOnline) setLastOnlineAt(Date.now());
  }, [isOnline]);

  const value = useMemo<NetworkValue>(
    () => ({
      isOnline,
      isForcedOffline,
      lastOnlineAt,
      setForcedOffline: (next: boolean) => {
        setForcedOffline(next);
        // Coming off the pin should retry rather than stay stuck on a stale
        // failure from before.
        if (!next) setBackendReachable(true);
      },
    }),
    [isOnline, isForcedOffline, lastOnlineAt],
  );

  return <NetworkContext.Provider value={value}>{children}</NetworkContext.Provider>;
}

/** Assumes online when used outside the provider, so components still render. */
export function useNetwork(): NetworkValue {
  return (
    useContext(NetworkContext) ?? {
      isOnline: true,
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
