export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fields?: { field: string; message: string }[]) {
    super(message);
  }
}

const KEY = 'vf.tokens';
export interface Tokens { access_token: string; refresh_token: string }

export function getTokens(): Tokens | null {
  try { return JSON.parse(localStorage.getItem(KEY) ?? 'null'); } catch { return null; }
}
export function setTokens(t: Tokens | null) {
  try { t ? localStorage.setItem(KEY, JSON.stringify(t)) : localStorage.removeItem(KEY); } catch { /* storage blocked */ }
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  const t = getTokens();
  if (!t) return false;
  // de-duplicate: parallel 401s share one refresh (rotating tokens would otherwise trip reuse detection)
  refreshing ??= fetch(`${API_URL}/api/auth/refresh`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: t.refresh_token }),
  }).then(async (r) => { if (!r.ok) { setTokens(null); return false; } setTokens(await r.json()); return true; })
    .finally(() => { refreshing = null; });
  return refreshing;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  const t = getTokens();
  if (t) headers.set('Authorization', `Bearer ${t.access_token}`);
  if (init.json !== undefined) { headers.set('Content-Type', 'application/json'); init.body = JSON.stringify(init.json); }
  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (res.status === 401 && retry && t && (await refresh())) return api<T>(path, init, false);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  const body = text ? JSON.parse(text) : {};
  if (!res.ok) {
    const e = body.error ?? {};
    throw new ApiError(res.status, e.code ?? 'error', e.message ?? res.statusText, e.fields);
  }
  return body as T;
}

export const wsUrl = (path: string, ticket: string) =>
  `${API_URL.replace(/^http/, 'ws')}${path}?ticket=${encodeURIComponent(ticket)}`;
