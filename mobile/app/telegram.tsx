import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Animated, AppState, Easing, Linking, Platform, Pressable, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { pollTelegramLink, startTelegramLink, TgLinkStart } from '../src/auth/api';
import { AuthErrorView } from '../src/auth/AuthErrorView';
import { authStore } from '../src/auth/authStore';
import { useAuthTheme } from '../src/auth/authTheme';
import { TelegramBrandIcon } from '../src/auth/BrandLogos';
import { AppLoader } from '../src/components/AppLoader';
import { Icon } from '../src/components/Icon';
import { t } from '../src/i18n';
import { SHADOW } from '../src/theme/shadow';
import { type } from '../src/theme/type';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';

function mmss(sec: number) {
  const s = Math.max(0, sec);
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r < 10 ? '0' : ''}${r}`;
}

export default function TelegramWaitScreen() {
  const { from } = useLocalSearchParams<{ from?: string }>();
  const fromProfile = from === 'profile';
  const { c, scheme } = useTheme();
  const at = useAuthTheme();
  const top = useTopInset();
  const ins = useSafeAreaInsets();

  const [link, setLink] = useState<TgLinkStart | null>(null);
  const [opening, setOpening] = useState(false);
  const [left, setLeft] = useState(0);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const linkRef = useRef<{ token: string; until: number } | null>(null);
  const inFlight = useRef(false);
  const doneRef = useRef(false);
  const pulse = useRef(new Animated.Value(0.45)).current;

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 800, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 0.4, duration: 800, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse]);

  const openBotUrl = useCallback(async (info: TgLinkStart) => {
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      window.open(info.url, '_blank', 'noopener,noreferrer');
      return;
    }
    const openedNative = await Linking.openURL(info.app).then(() => true, () => false);
    if (!openedNative) {
      await Linking.openURL(info.url).then(() => true, () => false);
    }
  }, []);

  const begin = useCallback(async (shouldOpen: boolean) => {
    if (opening) return;
    setOpening(true);
    setErrMsg(null);
    doneRef.current = false;
    try {
      const info = await startTelegramLink();
      setLink(info);
      const until = Date.now() + info.expiresIn * 1000;
      linkRef.current = { token: info.token, until };
      setLeft(info.expiresIn);
      if (shouldOpen) await openBotUrl(info);
    } catch {
      setErrMsg(t('auth.errSub'));
    } finally {
      setOpening(false);
    }
  }, [opening, openBotUrl]);

  const startedOnce = useRef(false);
  useEffect(() => {
    if (startedOnce.current) return;
    startedOnce.current = true;
    void begin(true);
  }, [begin]);

  const onBack = useCallback(() => {
    if (router.canGoBack()) router.back();
    else router.replace('/login');
  }, []);

  const finishSuccess = useCallback(() => {
    if (fromProfile) router.dismissAll();
    else router.replace('/chat');
  }, [fromProfile]);

  useEffect(() => {
    let alive = true;
    const check = async () => {
      if (!alive || doneRef.current || inFlight.current) return;
      const cur = linkRef.current;
      if (!cur) return;
      if (Date.now() >= cur.until) {
        linkRef.current = null;
        setErrMsg(t('auth.tgExpired'));
        return;
      }
      inFlight.current = true;
      try {
        const res = await pollTelegramLink(cur.token);
        if (!alive || doneRef.current) return;
        if (res.state === 'ok') {
          doneRef.current = true;
          await authStore.signIn(res.signed.session, res.signed.user);
          if (fromProfile) {
            router.replace('/profile');
          } else {
            finishSuccess();
          }
        } else if (res.state === 'expired') {
          linkRef.current = null;
          setErrMsg(t('auth.tgExpired'));
        }
      } catch {
        // Уақытша желі үзілгенде келесі циклде қайта тексеріледі.
      } finally {
        inFlight.current = false;
      }
    };
    const id = setInterval(() => void check(), 2000);
    const sub = AppState.addEventListener('change', (st) => {
      if (st === 'active') void check();
    });
    const onVis = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'visible') void check();
    };
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', onVis);
    }
    return () => {
      alive = false;
      clearInterval(id);
      sub.remove();
      if (Platform.OS === 'web' && typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', onVis);
      }
    };
  }, [finishSuccess, fromProfile]);

  useEffect(() => {
    if (left <= 0) return;
    const id = setInterval(() => {
      const u = linkRef.current?.until;
      setLeft(u ? Math.max(0, Math.round((u - Date.now()) / 1000)) : 0);
    }, 1000);
    return () => clearInterval(id);
  }, [left > 0]); // eslint-disable-line react-hooks/exhaustive-deps

  if (errMsg !== null) {
    return (
      <AuthErrorView
        message={errMsg}
        busy={opening}
        onRetry={() => void begin(true)}
        onBack={onBack}
      />
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ paddingTop: top + 8, paddingHorizontal: 20, height: top + 52, justifyContent: 'center' }}>
        <Pressable
          onPress={onBack}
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
      </View>

      <View style={{ flex: 1, paddingHorizontal: 24, alignItems: 'center', justifyContent: 'center', gap: 20 }}>
        <View
          style={{
            width: 96,
            height: 96,
            borderRadius: 28,
            backgroundColor: at.tgBg,
            borderWidth: 1,
            borderColor: at.tgBorder,
            alignItems: 'center',
            justifyContent: 'center',
            boxShadow: SHADOW.bar,
          }}
        >
          <TelegramBrandIcon size={46} color={at.tgFg} />
        </View>

        <View style={{ gap: 6, alignItems: 'center' }}>
          <Text style={{ ...type.display, color: c.textPrimary, textAlign: 'center' }}>
            {t('auth.s1Title')}
          </Text>
          <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', maxWidth: 300 }}>
            {t('auth.s1Sub')}
          </Text>
        </View>

        <View style={{ paddingHorizontal: 14, paddingVertical: 8, borderRadius: 999, backgroundColor: c.bgSurface, flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <Animated.View style={{ width: 8, height: 8, borderRadius: 999, backgroundColor: at.blueAccent, opacity: pulse }} />
          <Text style={{ ...type.labelMedium, color: c.textSecondary }}>
            @{link?.bot ?? 'halaldamu_bot'}{left > 0 ? ` · ${mmss(left)}` : ''}
          </Text>
        </View>
      </View>

      <View style={{ paddingHorizontal: 24, paddingBottom: Math.max(ins.bottom, 16) + 8, gap: 10 }}>
        <Pressable
          onPress={() => (link ? void openBotUrl(link) : void begin(true))}
          disabled={opening}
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
            gap: 8,
            opacity: opening ? 0.7 : pressed ? 0.88 : 1,
            boxShadow: SHADOW.bar,
          })}
        >
          {opening ? <AppLoader size="sm" color={at.tgFg} /> : <TelegramBrandIcon size={20} color={at.tgFg} />}
          <Text style={{ ...type.heading, color: at.tgFg }}>{t('auth.openTg')}</Text>
        </Pressable>

        <Pressable
          onPress={onBack}
          accessibilityRole="button"
          style={({ pressed }) => ({
            height: 44,
            borderRadius: 999,
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: pressed ? c.bgSurface : 'transparent',
          })}
        >
          <Text style={{ ...type.bodyStrong, color: c.textSecondary }}>{t('auth.otherWay')}</Text>
        </Pressable>
      </View>
    </View>
  );
}
