// Telegram-ның ресми кіруі (OpenID Connect + PKCE): сервер TELEGRAM_LOGIN_CLIENT_ID / REDIRECT бергенде ғана істейді.
// Әйтпесе қосымша бот арқылы растауға (/telegram) өтеді.
import Constants from 'expo-constants';
import * as Crypto from 'expo-crypto';
import * as Linking from 'expo-linking';
import * as WebBrowser from 'expo-web-browser';
import { Platform } from 'react-native';
import type { AuthConfig, TgLoginConfig } from './api';
import { secureStorage } from './storage';

const BASE = 'https://oauth.telegram.org';
const SCOPE = 'openid profile telegram:bot_access';
const PENDING_KEY = 'tg_oidc_pending.v1';
const TTL_MS = 15 * 60_000;

type Pending = TgLoginConfig & { verifier: string; state: string; nonce: string; at: number };

export class TgOidcError extends Error {
  code: 'expired' | 'failed' | 'state';
  constructor(code: 'expired' | 'failed' | 'state') {
    super(code);
    this.code = code;
  }
}

const hex = (n: number) => Array.from(Crypto.getRandomBytes(n), (b) => b.toString(16).padStart(2, '0')).join('');
const form = (o: Record<string, string>) => Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');

export function getOfficialTelegramConfig(cfg: AuthConfig): TgLoginConfig | null {
  // Ресми OIDC redirect_uri (app...-login.tg.dev) Android App Links арқылы APK-ға оралады —
  // веб-браузерде жұмыс істемейді, сондықтан вебте бот арқылы растауға (/telegram) өтеміз.
  if (Platform.OS === 'web') return null;
  const tg = cfg.telegramLogin;
  const host = (Constants.expoConfig?.extra as { tgLoginHost?: string | null } | undefined)?.tgLoginHost;
  if (!tg || !host) return null;
  return tg.redirectUri === `https://${host}/tglogin` ? tg : null;
}

async function fetchCrossAppUrl(query: string): Promise<string | null> {
  const stop = new AbortController();
  const id = setTimeout(() => stop.abort(), 8000);
  try {
    const r = await fetch(`${BASE}/crossapp?${query}`, { headers: { Accept: 'application/json' }, signal: stop.signal });
    const j = (await r.json()) as { url?: string; result?: { url?: string } };
    const u = j.url ?? j.result?.url;
    return r.ok && u && /^(tg:\/\/|https:\/\/t\.me\/)/.test(u) ? u : null;
  } catch {
    return null;
  } finally {
    clearTimeout(id);
  }
}

export async function startTelegramOidc(cfg: TgLoginConfig): Promise<void> {
  const verifier = hex(32);
  const state = hex(16);
  const nonce = hex(16);
  const hash = await Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, verifier, { encoding: Crypto.CryptoEncoding.BASE64 });
  const pending: Pending = { ...cfg, verifier, state, nonce, at: Date.now() };
  await secureStorage.set(PENDING_KEY, JSON.stringify(pending));
  const q = {
    client_id: cfg.clientId,
    response_type: 'code',
    scope: SCOPE,
    redirect_uri: cfg.redirectUri,
    state,
    nonce,
    code_challenge: hash.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''),
    code_challenge_method: 'S256',
  };
  const sdkKey = Platform.OS === 'ios' ? 'ios_sdk' : 'android_sdk';
  const appUrl = await fetchCrossAppUrl(form({ ...q, [sdkKey]: '1' }));
  if (appUrl && await Linking.openURL(appUrl).then(() => true, () => false)) return;
  await WebBrowser.openBrowserAsync(`${BASE}/auth?${form(q)}`);
}

export async function finishTelegramOidc(p: { code?: string; error?: string; state?: string }): Promise<{ idToken: string; nonce: string } | null> {
  if (!p.code && !p.error) return null;
  const raw = await secureStorage.get(PENDING_KEY);
  let s: Pending | null = null;
  if (raw) {
    try { s = JSON.parse(raw) as Pending; } catch { s = null; }
  }
  // Егер Telegram state қайтарса, оның сәйкестігін тексереміз; кейбір Android/tg.dev оралулары state-ті түсіріп жібереді —
  // ол жағдайда PKCE code_verifier мен id_token ішіндегі nonce толық қорғайды.
  if (p.state && s?.state && p.state !== s.state) throw new TgOidcError('state');
  await secureStorage.remove(PENDING_KEY);
  if (p.error) {
    if (/denied|cancel/i.test(p.error)) return null;
    throw new TgOidcError('failed');
  }
  if (!s || !p.code || Date.now() - s.at > TTL_MS) throw new TgOidcError('expired');
  const r = await fetch(`${BASE}/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json' },
    body: form({
      grant_type: 'authorization_code',
      client_id: s.clientId,
      code: p.code,
      redirect_uri: s.redirectUri,
      code_verifier: s.verifier,
    }),
  }).catch(() => null);
  const j = r?.ok ? ((await r.json().catch(() => null)) as { id_token?: string } | null) : null;
  if (!j?.id_token) throw new TgOidcError('failed');
  return { idToken: j.id_token, nonce: s.nonce };
}
