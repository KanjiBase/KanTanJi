import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';

import * as authApi from '../api/auth';
import { ApiError, setAuthTokenProvider } from '../api/client';
import { clearAll as clearOfflineCache } from '../offline/cache';
import type { User } from '../types';

const STORAGE_KEY = '@kantanji/session';

type StoredSession = {
  token: string;
  user: User;
};

type AuthValue = {
  user: User | null;
  token: string | null;
  /** True while the persisted session is being read from storage on start-up. */
  isRestoring: boolean;
  isAuthenticated: boolean;
  /** Set when the user chose "continue as guest" instead of signing in. */
  isGuest: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (
    username: string,
    password: string,
    displayName?: string,
    role?: 'student' | 'teacher',
  ) => Promise<void>;
  continueAsGuest: () => void;
  logout: () => Promise<void>;
  /** Rename yourself. The username is fixed; only the display name moves. */
  setDisplayName: (displayName: string) => Promise<void>;
  /** Replace the password, proving you know the current one. */
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
};

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<StoredSession | null>(null);
  const [isRestoring, setIsRestoring] = useState(true);
  const [isGuest, setIsGuest] = useState(false);

  // A ref keeps the token readable from the API client without re-registering
  // the provider on every render.
  const tokenRef = useRef<string | null>(null);
  tokenRef.current = session?.token ?? null;

  useEffect(() => {
    setAuthTokenProvider(() => tokenRef.current);
  }, []);

  const persist = useCallback(async (next: StoredSession | null) => {
    setSession(next);
    tokenRef.current = next?.token ?? null;
    try {
      if (next) await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      else await AsyncStorage.removeItem(STORAGE_KEY);
    } catch {
      // Storage being unavailable must never break the session in memory.
    }
  }, []);

  // Restore a previous session and make sure the token is still valid.
  useEffect(() => {
    let cancelled = false;

    (async () => {
      try {
        const raw = await AsyncStorage.getItem(STORAGE_KEY);
        if (!raw) return;
        const stored = JSON.parse(raw) as StoredSession;
        if (cancelled || !stored?.token) return;

        setSession(stored);
        tokenRef.current = stored.token;

        const user = await authApi.fetchCurrentUser();
        if (!cancelled) setSession({ token: stored.token, user });
      } catch (error) {
        // An expired/invalid token gets cleared; a network hiccup does not.
        if (error instanceof ApiError && error.status === 401) {
          await persist(null);
        }
      } finally {
        if (!cancelled) setIsRestoring(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [persist]);

  const login = useCallback(
    async (username: string, password: string) => {
      const response = await authApi.login(username, password);
      setIsGuest(false);
      await persist({ token: response.access_token, user: response.user });
    },
    [persist],
  );

  const register = useCallback(
    async (
      username: string,
      password: string,
      displayName?: string,
      role: 'student' | 'teacher' = 'student',
    ) => {
      const response = await authApi.register(username, password, displayName, role);
      setIsGuest(false);
      await persist({ token: response.access_token, user: response.user });
    },
    [persist],
  );

  const continueAsGuest = useCallback(() => setIsGuest(true), []);

  // Both of these live here rather than in the settings screen because they
  // change the stored session, not just the server. A renamed user whose
  // persisted copy still says the old name would revert on the next reload.
  const setDisplayName = useCallback(
    async (displayName: string) => {
      const updated = await authApi.updateDisplayName(displayName);
      await persist(
        tokenRef.current ? { token: tokenRef.current, user: updated } : null,
      );
    },
    [persist],
  );

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      const response = await authApi.changePassword(currentPassword, newPassword);
      await persist({ token: response.access_token, user: response.user });
    },
    [persist],
  );

  const logout = useCallback(async () => {
    setIsGuest(false);
    await persist(null);
    // Cached decks belong to the account that downloaded them — a shared device
    // must not leave one user's material behind for the next.
    await clearOfflineCache();
  }, [persist]);

  const value = useMemo<AuthValue>(
    () => ({
      user: session?.user ?? null,
      token: session?.token ?? null,
      isRestoring,
      isAuthenticated: session !== null,
      isGuest,
      login,
      register,
      continueAsGuest,
      logout,
      setDisplayName,
      changePassword,
    }),
    [
      session,
      isRestoring,
      isGuest,
      login,
      register,
      continueAsGuest,
      logout,
      setDisplayName,
      changePassword,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside an AuthProvider');
  return value;
}
