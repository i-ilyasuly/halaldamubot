import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';
import { authTelegramOidc, fetchAuthConfig } from '../src/auth/api';
import { AuthErrorView } from '../src/auth/AuthErrorView';
import { authStore } from '../src/auth/authStore';
import { AUTH_THEME } from '../src/auth/authTheme';
import { TelegramBrandIcon } from '../src/auth/BrandLogos';
import { finishTelegramOidc, getOfficialTelegramConfig, startTelegramOidc, TgOidcError } from '../src/auth/telegramLogin';
import { t } from '../src/i18n';
import { font } from '../src/theme/fonts';
import { useTheme } from '../src/theme/useTheme';

const first = (v?: string | string[]) => (Array.isArray(v) ? v[0] : v);

export default function TelegramOidcReturn() {
  const { c, scheme } = useTheme();
  const at = AUTH_THEME[scheme];
  const params = useLocalSearchParams<{ code?: string | string[]; error?: string | string[]; state?: string | string[] }>();
  const code = first(params.code);
  const error = first(params.error);
  const state = first(params.state);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const ran = useRef<string | null>(null);

  useEffect(() => {
    void Promise.resolve(WebBrowser.dismissBrowser()).catch(() => undefined);
  }, []);

  const goBack = useCallback(() => {
    if (router.canGoBack()) router.back();
    else router.replace('/login');
  }, []);

  const run = useCallback(async () => {
    setErrMsg(null);
    try {
      const tok = await finishTelegramOidc({ code, error, state });
      if (!tok) {
        goBack();
        return;
      }
      const signed = await authTelegramOidc(tok.idToken, tok.nonce);
      await authStore.signIn(signed.session, signed.user);
      router.replace('/chat');
    } catch (e) {
      if (e instanceof TgOidcError && e.code === 'state') {
        goBack();
        return;
      }
      setErrMsg(e instanceof TgOidcError && e.code === 'expired' ? t('auth.tgExpired') : t('auth.errSub'));
    }
  }, [code, error, state, goBack]);

  const key = [code, error, state].filter(Boolean).join('|');
  useEffect(() => {
    if (!code && !error) return;
    if (ran.current === key) return;
    ran.current = key;
    void run();
  }, [code, error, key, run]);

  const retry = useCallback(async () => {
    const cfg = await fetchAuthConfig();
    const official = getOfficialTelegramConfig(cfg);
    if (official) {
      await startTelegramOidc(official).catch(() => setErrMsg(t('auth.errSub')));
    } else {
      router.replace('/telegram');
    }
  }, []);

  if (errMsg !== null) {
    return <AuthErrorView message={errMsg} onRetry={() => void retry()} onBack={goBack} />;
  }

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center', gap: 18, paddingHorizontal: 24 }}>
      <View style={{ width: 96, height: 96, borderRadius: 28, backgroundColor: at.tgBg, borderWidth: 1, borderColor: at.tgBorder, alignItems: 'center', justifyContent: 'center' }}>
        <TelegramBrandIcon size={46} color={at.tgFg} />
      </View>
      <ActivityIndicator color={at.tgFg} />
      <Text style={{ fontFamily: font.semibold, fontSize: 18, color: c.textPrimary, textAlign: 'center' }}>
        {t('auth.signingIn')}
      </Text>
    </View>
  );
}
