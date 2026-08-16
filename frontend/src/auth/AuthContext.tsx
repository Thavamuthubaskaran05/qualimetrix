import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import { api } from "../api/client";
import { setToken as persistToken } from "../api/client";
import type { LoginResponse } from "../api/types";

interface AuthState {
  user: LoginResponse | null;
  loading: boolean;
  error: string | null;
  login: (email: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | undefined>(undefined);

const USER_KEY = "qm_user";

function loadStoredUser(): LoginResponse | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as LoginResponse;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<LoginResponse | null>(() => loadStoredUser());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const login = async (email: string) => {
    setLoading(true);
    setError(null);
    try {
      const resp = await api.login(email);
      persistToken(resp.access_token);
      localStorage.setItem(USER_KEY, JSON.stringify(resp));
      setUser(resp);
    } catch (e) {
      setError(e instanceof Error ? e.message : "login failed");
      throw e;
    } finally {
      setLoading(false);
    }
  };

  const logout = () => {
    persistToken(null);
    localStorage.removeItem(USER_KEY);
    setUser(null);
  };

  const value = useMemo(() => ({ user, loading, error, login, logout }), [user, loading, error]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
