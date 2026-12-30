import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';

import * as authApi from '../api/auth';
import { ApiError, setAuthTokenProvider } from '../api/client';
import { activate, destroyActive, requestPersistence } from '../offline/db';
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
  /** Delete the account for good, proving you know the password; then sign out. */
  deleteAccount: (password: string) => Promise<void>;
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
    // Open this account's local store before anything renders with the new
    // session, so no screen reads the previous account's — or the guest's —
    // copies by mistake.
    activate(next?.user.id ?? null);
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

        activate(stored.user.id);
        setSession(stored);
        tokenRef.current = stored.token;

        const user = await authApi.fetchCurrentUser();
        if (!cancelled) setSession({ token: stored.token, user });
      } catch (error) {
        // An expired/invalid token gets cleared; a network hiccup does not.
        // Clearing the session does *not* delete the account's local store:
        // anything queued offline is still there when they sign in again.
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
      // Ask the browser to keep this account's offline data (no-op on phones).
      void requestPersistence();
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
      void requestPersistence();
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

  /** End the session at once, and only then wait for its data to be deleted. */
  const leave = useCallback(async () => {
    setIsGuest(false);
    const deleted = destroyActive();
    await persist(null);
    await deleted;
  }, [persist]);

  const deleteAccount = useCallback(
    async (password: string) => {
      // The server goes first: if it refuses (wrong password), nothing here
      // changes. Once it has deleted the account there is nothing left to sync
      // to, so the device's copy goes the same way as on sign-out.
      await authApi.deleteAccount(password);
      await leave();
    },
    [leave],
  );

  const logout = useCallback(async () => {
    // Everything on the device belongs to the account that put it there — a
    // shared device must not leave one learner's decks, garden or unsynced
    // practice behind for the next. The sign-out dialog warns first when the
    // queue is not empty.
    await leave();
  }, [leave]);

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
      deleteAccount,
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
      deleteAccount,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside an AuthProvider');
  return value;
}
