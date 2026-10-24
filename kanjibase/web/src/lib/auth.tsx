import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { get, getToken, post, setToken } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  ready: boolean;
  isReviewer: boolean;
  isAdmin: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, password: string, displayName: string) => Promise<void>;
  logout: () => void;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const qc = useQueryClient();

  useEffect(() => {
    if (!getToken()) {
      setReady(true);
      return;
    }
    get<User>("/auth/me")
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setReady(true));
  }, []);

  const accept = useCallback(
    (result: { access_token: string; user: User }) => {
      setToken(result.access_token);
      setUser(result.user);
      qc.invalidateQueries();
    },
    [qc],
  );

  const value = useMemo<AuthState>(
    () => ({
      user,
      ready,
      isReviewer: user?.role === "reviewer" || user?.role === "admin",
      isAdmin: user?.role === "admin",
      login: async (username, password) => accept(await post("/auth/login", { username, password })),
      register: async (username, password, display_name) =>
        accept(await post("/auth/register", { username, password, display_name })),
      logout: () => {
        setToken(null);
        setUser(null);
        qc.invalidateQueries();
      },
    }),
    [user, ready, accept, qc],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
