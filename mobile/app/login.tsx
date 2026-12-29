import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Image, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { fetchAuthConfig } from '../src/auth/api';
import { AuthErrorView } from '../src/auth/AuthErrorView';
import { AuthHero } from '../src/auth/AuthHero';
import { AUTH_THEME } from '../src/auth/authTheme';
import { authStore } from '../src/auth/authStore';
import { AppleBrandIcon, GoogleBrandIcon, TelegramBrandIcon } from '../src/auth/BrandLogos';
import { signInWithGoogle } from '../src/auth/google';
import { getOfficialTelegramConfig, startTelegramOidc } from '../src/auth/telegramLogin';
import { Icon } from '../src/components/Icon';
import { Key, t } from '../src/i18n';
import { prefsStore, usePrefs } from '../src/prefs';
import { font } from '../src/theme/fonts';
import { SHADOW } from '../src/theme/shadow';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';

const LOGO = require('../assets/icon.png');
const TITLE_KEYS: readonly Key[] = ['auth.t0', 'auth.t1', 'auth.t2', 'auth.t3'];

export default function LoginScreen() {
  const { from } = useLocalSearchParams<{ from?: string }>();
  const fromProfile = from === 'profile';
  const prefs = usePrefs();
  const { c, scheme } = useTheme();
  const at = AUTH_THEME[scheme];
  const top = useTopInset();
  const ins = useSafeAreaInsets();

  const [slide, setSlide] = useState(0);
  const [tgBusy, setTgBusy] = useState(false);
  const [gBusy, setGBusy] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [lastMethod, setLastMethod] = useState<'tg' | 'google'>('tg');

  useEffect(() => {
    void fetchAuthConfig();
  }, []);

  const finishSuccess = useCallback(() => {
    if (fromProfile && router.canGoBack()) router.back();
    else router.replace('/chat');
  }, [fromProfile]);

  const onGuest = useCallback(async () => {
    await authStore.skipGuest();
    finishSuccess();
  }, [finishSuccess]);

  const onTelegram = useCallback(async () => {
    if (tgBusy || gBusy) return;
    setLastMethod('tg');
    setErrMsg(null);
    setTgBusy(true);
    try {
      const cfg = await fetchAuthConfig();
      const official = getOfficialTelegramConfig(cfg);
      if (official) {
        await startTelegramOidc(official);
        return;
      }
      router.push(fromProfile ? '/telegram?from=profile' : '/telegram');
    } catch {
      setErrMsg(t('auth.errSub'));
    } finally {
      setTgBusy(false);
    }
  }, [tgBusy, gBusy, fromProfile]);

  const onGoogle = useCallback(async () => {
    if (tgBusy || gBusy) return;
    setLastMethod('google');
    setErrMsg(null);
    setGBusy(true);
    try {
      const res = await signInWithGoogle();
      if (res.ok) {
        finishSuccess();
      } else if (!res.cancelled) {
        setErrMsg(t(res.messageKey));
      }
    } finally {
      setGBusy(false);
    }
  }, [tgBusy, gBusy, finishSuccess]);

  const onApple = useCallback(() => {
    setLastMethod('google');
    setErrMsg(t('auth.appleSoon'));
  }, []);

  if (errMsg !== null) {
    return (
      <AuthErrorView
        message={errMsg}
        busy={tgBusy || gBusy}
        onRetry={() => {
          setErrMsg(null);
          if (lastMethod === 'google') void onGoogle();
          else void onTelegram();
        }}
        onBack={() => setErrMsg(null)}
      />
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      {/* Жоғарыдан төмен жұмсақ жалбыз градиенті */}
      <Svg style={StyleSheet.absoluteFill} width="100%" height="100%" preserveAspectRatio="none">
        <Defs>
          <LinearGradient id="authBg" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor={at.stageTop} />
            <Stop offset="0.52" stopColor={at.stageMid} />
            <Stop offset="0.68" stopColor={c.bgBase} />
            <Stop offset="1" stopColor={c.bgBase} />
          </LinearGradient>
        </Defs>
        <Rect x="0" y="0" width="100%" height="100%" fill="url(#authBg)" />
      </Svg>

      {/* Жоғарғы жолақ: Medeo өлшемдері (top+8, x:20, h:44) */}
      <View style={{ paddingTop: top + 8, paddingHorizontal: 20, height: top + 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
          {fromProfile ? (
            <Pressable
              onPress={() => (router.canGoBack() ? router.back() : router.replace('/chat'))}
              accessibilityRole="button"
              accessibilityLabel={t('prof.back')}
              hitSlop={8}
              style={({ pressed }) => ({
                width: 40,
                height: 40,
                borderRadius: 999,
                backgroundColor: pressed ? c.borderDefault : c.bgSurface,
                alignItems: 'center',
                justifyContent: 'center',
              })}
            >
              <Icon name="chevL20" color={c.textPrimary} />
            </Pressable>
          ) : null}
          <Image
            source={LOGO}
            style={{ width: 34, height: 34, borderRadius: 10, boxShadow: SHADOW.bar }}
            resizeMode="cover"
          />
          <Text style={{ fontFamily: font.semibold, fontSize: 16, color: c.textPrimary }}>Halal ma?</Text>
        </View>

        {/* Тіл ауыстырғышы: h:40 p:4, ішкісі h:32 px:14 */}
        <View style={{ height: 40, borderRadius: 999, padding: 4, flexDirection: 'row', alignItems: 'center', backgroundColor: c.bgSurface2 }}>
          {([['kk', 'Қаз'], ['ru', 'Рус']] as const).map(([code, label]) => {
            const active = prefs.lang === code;
            return (
              <Pressable
                key={code}
                onPress={() => prefsStore.set({ lang: code })}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
                style={{
                  height: 32,
                  paddingHorizontal: 14,
                  borderRadius: 999,
                  alignItems: 'center',
                  justifyContent: 'center',
                  backgroundColor: active ? c.bgBase : 'transparent',
                  ...(active ? { boxShadow: SHADOW.bar } : {}),
                }}
              >
                <Text style={{ fontFamily: font.semibold, fontSize: 13, color: active ? c.textPrimary : c.textSecondary }}>{label}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {/* Ортаңғы бөлік: 4 слайдты hero */}
      <View style={{ flex: 1 }}>
        <AuthHero slide={slide} onSlide={setSlide} />
      </View>

      {/* Төменгі панель: Medeo өлшемдері (x:24, min-h:72, 18, 4×30, 26, h:52) */}
      <View style={{ paddingHorizontal: 24, paddingTop: 8, paddingBottom: Math.max(ins.bottom, 16) + 8 }}>
        <View style={{ minHeight: 72, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 22, lineHeight: 28, color: c.textPrimary, textAlign: 'center' }}>
            {t(TITLE_KEYS[slide])}
          </Text>
        </View>

        <View style={{ height: 18 }} />

        {/* 4 сегмент индикаторы (4×30, gap 6) */}
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6 }}>
          {[0, 1, 2, 3].map((i) => (
            <Pressable
              key={i}
              onPress={() => setSlide(i)}
              hitSlop={8}
              accessibilityRole="button"
              style={{
                height: 4,
                width: 30,
                borderRadius: 999,
                backgroundColor: i <= slide ? at.segOn : at.segOff,
              }}
            />
          ))}
        </View>

        <View style={{ height: 26 }} />

        {/* Telegram — ашық көк тоналды батырма (h:52, r:999) */}
        <Pressable
          onPress={() => void onTelegram()}
          disabled={tgBusy || gBusy}
          accessibilityRole="button"
          style={({ pressed }) => ({
            height: 52,
            borderRadius: 999,
            backgroundColor: at.tgBg,
            borderWidth: 1,
            borderColor: at.tgBorder,
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 10,
            opacity: tgBusy || gBusy ? 0.72 : pressed ? 0.88 : 1,
            boxShadow: SHADOW.bar,
          })}
        >
          {tgBusy ? <ActivityIndicator color={at.tgFg} /> : <TelegramBrandIcon size={20} color={at.tgFg} />}
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: at.tgFg }}>{t('auth.tg')}</Text>
        </Pressable>

        {/* Android: тек Google (Apple мүлде көрінбейді). iOS: Google + Apple қатар */}
        {Platform.OS !== 'ios' ? (
          <Pressable
            onPress={() => void onGoogle()}
            disabled={tgBusy || gBusy}
            accessibilityRole="button"
            style={({ pressed }) => ({
              marginTop: 10,
              height: 52,
              borderRadius: 999,
              backgroundColor: pressed ? c.bgSurface2 : c.bgSurface,
              borderWidth: 1,
              borderColor: c.borderDefault,
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 10,
              opacity: tgBusy || gBusy ? 0.72 : 1,
            })}
          >
            {gBusy ? <ActivityIndicator color={c.textPrimary} /> : <GoogleBrandIcon size={18} />}
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textPrimary }}>{t('auth.googleFull')}</Text>
          </Pressable>
        ) : (
          <View style={{ marginTop: 10, flexDirection: 'row', gap: 10 }}>
            <Pressable
              onPress={() => void onGoogle()}
              disabled={tgBusy || gBusy}
              accessibilityRole="button"
              style={({ pressed }) => ({
                flex: 1,
                height: 52,
                borderRadius: 999,
                backgroundColor: pressed ? c.bgSurface2 : c.bgSurface,
                borderWidth: 1,
                borderColor: c.borderDefault,
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
                opacity: tgBusy || gBusy ? 0.72 : 1,
              })}
            >
              {gBusy ? <ActivityIndicator color={c.textPrimary} /> : <GoogleBrandIcon size={18} />}
              <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textPrimary }}>{t('auth.google')}</Text>
            </Pressable>
            <Pressable
              onPress={onApple}
              disabled={tgBusy || gBusy}
              accessibilityRole="button"
              style={({ pressed }) => ({
                flex: 1,
                height: 52,
                borderRadius: 999,
                backgroundColor: pressed ? c.bgSurface2 : c.bgSurface,
                borderWidth: 1,
                borderColor: c.borderDefault,
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
              })}
            >
              <AppleBrandIcon size={17} color={c.textPrimary} />
              <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textPrimary }}>{t('auth.apple')}</Text>
            </Pressable>
          </View>
        )}

        {/* Келісім мәтіні (құсбелгісіз) */}
        <Text style={{ marginTop: 10, fontFamily: font.regular, fontSize: 11, lineHeight: 15, color: c.textTertiary, textAlign: 'center' }}>
          {t('auth.consentPre')}
          <Text onPress={() => router.push('/info?page=terms')} style={{ textDecorationLine: 'underline', color: c.textSecondary }}>
            {t('auth.consentTerms')}
          </Text>
          {t('auth.consentMid')}
          <Text onPress={() => router.push('/info?page=privacy')} style={{ textDecorationLine: 'underline', color: c.textSecondary }}>
            {t('auth.consentPrivacy')}
          </Text>
          {t('auth.consentPost')}
        </Text>

        {/* Қонақ ретінде өту (h:44) */}
        <Pressable
          onPress={() => void onGuest()}
          accessibilityRole="button"
          style={({ pressed }) => ({
            marginTop: 6,
            height: 44,
            alignSelf: 'center',
            paddingHorizontal: 16,
            alignItems: 'center',
            justifyContent: 'center',
            opacity: pressed ? 0.6 : 1,
          })}
        >
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textPrimary, textDecorationLine: 'underline' }}>
            {t('auth.guest')}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}
