import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { prefsStore } from '../prefs';
import { AuthApiError, authLogout, authRefresh, AuthSession, AuthUser, patchAuthMe } from './api';
import { secureStorage } from './storage';

export type AuthState = {
  ready: boolean;
  user: AuthUser | null;
  skipped: boolean;
};

const STATE_KEY = 'auth.v1';
const TOKENS_KEY = 'auth_tokens.v1';
const REFRESH_MARGIN_MS = 5 * 60_000;

let state: AuthState = { ready: false, user: null, skipped: false };
let tokens: AuthSession | null = null;
let loadPromise: Promise<void> | null = null;
let refreshPromise: Promise<void> | null = null;
const subs = new Set<() => void>();

function emit(next: AuthState) {
  state = next;
  subs.forEach((f) => f());
}

async function persistState(next: AuthState) {
  await AsyncStorage.setItem(STATE_KEY, JSON.stringify({ user: next.user, skipped: next.skipped })).catch(() => {});
}

async function persistTokens(next: AuthSession | null) {
  tokens = next;
  if (next) await secureStorage.set(TOKENS_KEY, JSON.stringify(next));
  else await secureStorage.remove(TOKENS_KEY);
}

function load(): Promise<void> {
  loadPromise ??= Promise.all([
    AsyncStorage.getItem(STATE_KEY).catch(() => null),
    secureStorage.get(TOKENS_KEY).catch(() => null),
  ]).then(([rawState, rawTokens]) => {
    let savedUser: AuthUser | null = null;
    let skipped = false;
    if (rawState) {
      try {
        const parsed = JSON.parse(rawState) as Partial<{ user: AuthUser | null; skipped: boolean }>;
        savedUser = parsed.user ?? null;
        skipped = Boolean(parsed.skipped);
      } catch { /* бүлінген жазбаны елемейміз */ }
    }
    if (rawTokens) {
      try {
        const parsed = JSON.parse(rawTokens) as AuthSession;
        if (parsed?.accessToken && parsed?.refreshToken) tokens = parsed;
      } catch { tokens = null; }
    }
    // Егер токен жоғалса, пайдаланушыны қонақ күйінде қалдырамыз.
    if (!tokens) savedUser = null;
    emit({ ready: true, user: savedUser, skipped: skipped || Boolean(savedUser) });
  }).catch(() => {
    emit({ ready: true, user: null, skipped: false });
  });
  return loadPromise;
}

export const authStore = {
  get: () => state,
  ready: load,
  subscribe: (f: () => void) => {
    void load();
    subs.add(f);
    return () => { subs.delete(f); };
  },
  async signIn(session: AuthSession, user: AuthUser): Promise<void> {
    await persistTokens(session);
    const next: AuthState = { ready: true, user, skipped: true };
    emit(next);
    await persistState(next);
    const displayName = (user.name || '').trim();
    if (displayName) prefsStore.set({ name: displayName });
  },
  async skipGuest(): Promise<void> {
    const next: AuthState = { ready: true, user: state.user, skipped: true };
    emit(next);
    await persistState(next);
  },
  async logout(): Promise<void> {
    const oldRefresh = tokens?.refreshToken;
    await persistTokens(null);
    const next: AuthState = { ready: true, user: null, skipped: true };
    emit(next);
    await persistState(next);
    if (oldRefresh) void authLogout(oldRefresh);
  },
  async resetAll(): Promise<void> {
    const oldRefresh = tokens?.refreshToken;
    await persistTokens(null);
    emit({ ready: true, user: null, skipped: false });
    await AsyncStorage.removeItem(STATE_KEY).catch(() => {});
    if (oldRefresh) void authLogout(oldRefresh);
  },
  async updateName(name: string): Promise<void> {
    const clean = name.trim();
    if (!clean || !state.user) return;
    const nextUser: AuthUser = { ...state.user, name: clean };
    const next: AuthState = { ...state, user: nextUser };
    emit(next);
    await persistState(next);
    if (tokens?.accessToken) {
      const serverUser = await patchAuthMe(tokens.accessToken, clean);
      if (serverUser) {
        const synced: AuthState = { ...state, user: serverUser };
        emit(synced);
        await persistState(synced);
      }
    }
  },
  async refreshIfNeeded(): Promise<void> {
    await load();
    if (!tokens?.refreshToken) return;
    const expMs = Date.parse(tokens.accessExpiresAt);
    if (Number.isFinite(expMs) && expMs - Date.now() > REFRESH_MARGIN_MS) return;
    if (refreshPromise) return refreshPromise;
    refreshPromise = (async () => {
      try {
        const res = await authRefresh(tokens!.refreshToken);
        await persistTokens(res.session);
        if (res.user) {
          const next: AuthState = { ready: true, user: res.user, skipped: true };
          emit(next);
          await persistState(next);
        }
      } catch (e) {
        if (e instanceof AuthApiError && e.status === 401 && ['refresh_revoked', 'refresh_expired', 'refresh_reused', 'refresh_invalid'].includes(e.code)) {
          await persistTokens(null);
          const next: AuthState = { ready: true, user: null, skipped: true };
          emit(next);
          await persistState(next);
        }
      } finally {
        refreshPromise = null;
      }
    })();
    return refreshPromise;
  },
};

export const useAuth = () => useSyncExternalStore(authStore.subscribe, authStore.get, authStore.get);
