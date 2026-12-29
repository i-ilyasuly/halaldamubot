import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { API_BASE, APP_SCHEMA } from '../api/client';

export type AuthProvider = 'telegram' | 'google' | 'apple';

export type AuthUser = {
  id: string;
  name: string;
  firstName?: string | null;
  lastName?: string | null;
  email?: string | null;
  photoUrl?: string | null;
  username?: string | null;
  provider: AuthProvider;
  providers: string[];
};

export type AuthSession = {
  accessToken: string;
  accessExpiresAt: string;
  refreshToken: string;
  refreshExpiresAt: string;
};

export type TgLoginConfig = { clientId: string; redirectUri: string };

export type AuthConfig = {
  ok: boolean;
  google: boolean;
  googleClientId: string | null;
  telegram: boolean;
  telegramBot: string;
  telegramLogin: TgLoginConfig | null;
  apple: boolean;
};

export type SignedInResponse = {
  ok: true;
  session: AuthSession;
  user: AuthUser;
  isNew: boolean;
};

export class AuthApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string) {
    super(code);
    this.status = status;
    this.code = code;
  }
}

const CFG_KEY = 'authCfg.v1';
const DEFAULT_CFG: AuthConfig = {
  ok: true,
  google: true,
  googleClientId: '574858688456-ls5c8i7064896durk6gh6l4jje40k42e.apps.googleusercontent.com',
  telegram: true,
  telegramBot: 'halaldamu_bot',
  telegramLogin: {
    clientId: '8734616545',
    redirectUri: 'https://app694630658-login.tg.dev/tglogin',
  },
  apple: false,
};

let memCfg: AuthConfig | null = null;

function clientInfo() {
  const version = Constants.expoConfig?.version ?? '1.0.0';
  return {
    platform: Platform.OS === 'ios' ? 'ios' : Platform.OS === 'android' ? 'android' : 'web',
    appVersion: version.slice(0, 20),
  };
}

async function authFetch<T>(
  path: string,
  opts: { method?: 'GET' | 'POST' | 'PATCH'; body?: Record<string, unknown>; accessToken?: string; timeoutMs?: number } = {},
): Promise<{ status: number; data: T }> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), opts.timeoutMs ?? 12_000);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method: opts.method ?? 'GET',
      signal: stop.signal,
      headers: {
        'Content-Type': 'application/json',
        'X-App-Schema': String(APP_SCHEMA),
        ...(opts.accessToken ? { Authorization: `Bearer ${opts.accessToken}` } : {}),
      },
      ...(opts.body ? { body: JSON.stringify(opts.body) } : {}),
    });
    const data = (await res.json().catch(() => ({}))) as T & { error?: string };
    return { status: res.status, data };
  } finally {
    clearTimeout(timer);
  }
}

export async function cachedAuthConfig(): Promise<AuthConfig> {
  if (memCfg) return memCfg;
  try {
    const raw = await AsyncStorage.getItem(CFG_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<AuthConfig>;
      if (parsed && typeof parsed.telegramBot === 'string') {
        memCfg = { ...DEFAULT_CFG, ...parsed };
        return memCfg;
      }
    }
  } catch { /* әдепкі баптауды қолданамыз */ }
  return DEFAULT_CFG;
}

export async function fetchAuthConfig(): Promise<AuthConfig> {
  try {
    const { status, data } = await authFetch<AuthConfig>('/v1/auth/config', { timeoutMs: 8000 });
    if (status === 200 && data && typeof data.telegramBot === 'string') {
      memCfg = { ...DEFAULT_CFG, ...data };
      AsyncStorage.setItem(CFG_KEY, JSON.stringify(memCfg)).catch(() => {});
      return memCfg;
    }
  } catch { /* кэшке не әдепкіге қайтады */ }
  return cachedAuthConfig();
}

export async function authGoogle(idToken: string, nonce: string): Promise<SignedInResponse> {
  const { status, data } = await authFetch<SignedInResponse & { error?: string }>('/v1/auth/google', {
    method: 'POST',
    body: { idToken, nonce, client: clientInfo() },
  });
  if (status !== 200 || !data.session) throw new AuthApiError(status, data.error ?? 'auth_failed');
  return data;
}

export async function authTelegramOidc(idToken: string, nonce?: string): Promise<SignedInResponse> {
  const { status, data } = await authFetch<SignedInResponse & { error?: string }>('/v1/auth/telegram/oidc', {
    method: 'POST',
    body: { idToken, ...(nonce ? { nonce } : {}), client: clientInfo() },
  });
  if (status !== 200 || !data.session) throw new AuthApiError(status, data.error ?? 'auth_failed');
  return data;
}

export type TgLinkStart = { ok: true; token: string; bot: string; url: string; app: string; expiresIn: number };

export async function startTelegramLink(): Promise<TgLinkStart> {
  const { status, data } = await authFetch<TgLinkStart & { error?: string }>('/v1/auth/telegram/link', {
    method: 'POST',
    body: {},
  });
  if (status !== 200 || !data.token) throw new AuthApiError(status, data.error ?? 'tg_start_failed');
  return data;
}

export async function pollTelegramLink(token: string): Promise<{ state: 'pending' } | { state: 'expired' } | { state: 'ok'; signed: SignedInResponse }> {
  const { status, data } = await authFetch<SignedInResponse & { error?: string }>('/v1/auth/telegram/link/poll', {
    method: 'POST',
    body: { token, client: clientInfo() },
  });
  if (status === 202) return { state: 'pending' };
  if (status === 410) return { state: 'expired' };
  if (status === 200 && data.session) return { state: 'ok', signed: data };
  throw new AuthApiError(status, data.error ?? 'tg_poll_failed');
}

export async function authRefresh(refreshToken: string): Promise<{ session: AuthSession; user?: AuthUser }> {
  const { status, data } = await authFetch<{ ok: boolean; session?: AuthSession; user?: AuthUser; error?: string }>('/v1/auth/refresh', {
    method: 'POST',
    body: { refreshToken },
  });
  if (status !== 200 || !data.session) throw new AuthApiError(status, data.error ?? 'refresh_failed');
  return { session: data.session, user: data.user };
}

export async function authLogout(refreshToken: string): Promise<void> {
  await authFetch('/v1/auth/logout', { method: 'POST', body: { refreshToken }, timeoutMs: 6000 }).catch(() => {});
}

export async function patchAuthMe(accessToken: string, name: string): Promise<AuthUser | null> {
  try {
    const { status, data } = await authFetch<{ ok: boolean; user?: AuthUser }>('/v1/auth/me', {
      method: 'PATCH',
      accessToken,
      body: { name },
    });
    return status === 200 && data.user ? data.user : null;
  } catch {
    return null;
  }
}
