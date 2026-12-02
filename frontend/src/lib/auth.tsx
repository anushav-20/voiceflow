'use client';
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, getTokens, setTokens, type Tokens } from './api';
import type { User } from './types';

interface AuthCtx { user: User | null; loading: boolean; login(e: string, p: string): Promise<void>; register(e: string, p: string, n: string): Promise<void>; logout(): void; reload(): Promise<void> }
const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    if (!getTokens()) { setUser(null); setLoading(false); return; }
    try { setUser(await api<User>('/api/me')); } catch { setTokens(null); setUser(null); }
    setLoading(false);
  }, []);
  useEffect(() => { void reload(); }, [reload]);

  const value = useMemo<AuthCtx>(() => ({
    user, loading, reload,
    async login(email, password) { setTokens(await api<Tokens>('/api/auth/login', { method: 'POST', json: { email, password } })); await reload(); },
    async register(email, password, name) { setTokens(await api<Tokens>('/api/auth/register', { method: 'POST', json: { email, password, name } })); await reload(); },
    logout() {
      const t = getTokens();
      if (t) void api('/api/auth/logout', { method: 'POST', json: { refresh_token: t.refresh_token } }).catch(() => {});
      setTokens(null); setUser(null);
    },
  }), [user, loading, reload]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useAuth = () => { const c = useContext(Ctx); if (!c) throw new Error('AuthProvider missing'); return c; };
