"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError, tokenStore } from "./api";
import type { User } from "./types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (data: Record<string, unknown>) => Promise<User>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    if (!tokenStore.get()) {
      setUser(null);
      setLoading(false);
      return;
    }
    // Only an auth rejection (401/403) means the token is bad. Network errors and 5xx (e.g. a
    // serverless cold start) are transient: retry, and never throw away a valid session for them.
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        setUser(await api.get<User>("/api/auth/me"));
        break;
      } catch (err) {
        const status = err instanceof ApiError ? err.status : 0;
        if (status === 401 || status === 403) {
          tokenStore.clear();
          setUser(null);
          break;
        }
        if (attempt === 2) setUser(null);
        else await new Promise((r) => setTimeout(r, 800 * (attempt + 1)));
      }
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const login = async (email: string, password: string) => {
    const r = await api.post<{ access_token: string; user: User }>("/api/auth/login", { email, password });
    tokenStore.set(r.access_token);
    setUser(r.user);
    return r.user;
  };

  const register = async (data: Record<string, unknown>) => {
    const r = await api.post<{ access_token: string; user: User }>("/api/auth/register", data);
    tokenStore.set(r.access_token);
    setUser(r.user);
    return r.user;
  };

  const logout = () => {
    tokenStore.clear();
    setUser(null);
  };

  return <Ctx.Provider value={{ user, loading, login, register, logout, refresh }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
