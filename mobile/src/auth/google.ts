import * as Crypto from 'expo-crypto';
import { nativeGoogle } from '../../modules/halal-google';
import type { Key } from '../i18n';
import { authGoogle, fetchAuthConfig } from './api';
import { authStore } from './authStore';

export type GoogleSignInResult =
  | { ok: true }
  | { ok: false; cancelled: true }
  | { ok: false; cancelled?: false; messageKey: Key };

export async function signInWithGoogle(): Promise<GoogleSignInResult> {
  if (!nativeGoogle) {
    return { ok: false, messageKey: 'auth.errNoGoogleService' };
  }
  try {
    const cfg = await fetchAuthConfig();
    if (!cfg.google || !cfg.googleClientId) {
      return { ok: false, messageKey: 'auth.errNoGoogleService' };
    }
    const nonce = Crypto.randomUUID();
    let idToken: string;
    try {
      idToken = await nativeGoogle.idToken(cfg.googleClientId, nonce);
    } catch (e) {
      const code = (e as { code?: string } | null)?.code ?? '';
      if (code === 'ERR_GOOGLE_CANCELLED') return { ok: false, cancelled: true };
      if (code === 'ERR_GOOGLE_NO_ACCOUNT') return { ok: false, messageKey: 'auth.errNoGoogleAccount' };
      if (code === 'ERR_GOOGLE_UNAVAILABLE') return { ok: false, messageKey: 'auth.errNoGoogleService' };
      return { ok: false, messageKey: 'auth.errSub' };
    }
    const signed = await authGoogle(idToken, nonce);
    await authStore.signIn(signed.session, signed.user);
    return { ok: true };
  } catch {
    return { ok: false, messageKey: 'auth.errSub' };
  }
}
