import React, { useEffect, useState } from 'react';
import { AppState, Platform, View, useWindowDimensions } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { prefsStore } from '../src/prefs';
import { authStore } from '../src/auth/authStore';
import { offlineStore } from '../src/offline';
import { api, warmUp } from '../src/api/client';
import { Stack } from 'expo-router';
import { useFonts } from 'expo-font';
import * as SplashScreen from 'expo-splash-screen';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { StatusBar } from 'expo-status-bar';
import { fontAssets } from '../src/theme/fonts';
import { useTheme } from '../src/theme/useTheme';
import { OverlayHost } from '../src/menu/overlayStore';
import { UpdateGate } from '../src/update/UpdateGate';
import { updateStore } from '../src/update/updateStore';
import { tipsStore } from '../src/chat/tips';

// Логотип қаріптер мен баптаулар жүктелгенше тұрады: бос экран жылт етпейді.
SplashScreen.preventAutoHideAsync().catch(() => {});

export default function RootLayout() {
  const [fontsLoaded, fontsFailed] = useFonts(fontAssets);
  const [bootReady, setBootReady] = useState(false);
  const { width: winW } = useWindowDimensions();
  useEffect(() => {
    let alive = true;
    Promise.all([prefsStore.ready(), authStore.ready(), updateStore.ready(), tipsStore.ready()])
      .catch(() => {})
      .finally(() => { if (alive) setBootReady(true); });
    return () => { alive = false; };
  }, []);
  const loaded = (fontsLoaded || !!fontsFailed) && bootReady;
  useEffect(() => { if (loaded) SplashScreen.hideAsync().catch(() => {}); }, [loaded]);
  const { c, scheme } = useTheme();
  useEffect(() => {
    warmUp();
    void authStore.refreshIfNeeded();
    void updateStore.check();
    void tipsStore.refresh();
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'active') {
        warmUp();
        void authStore.refreshIfNeeded();
        void updateStore.check();
        void tipsStore.refresh();
      }
    });
    return () => sub.remove();
  }, []);
  // Офлайн база жүктелген болса, жаңа нұсқа шыққанда өзі жаңарады.
  useEffect(() => {
    const timer = setTimeout(async () => {
      try {
        await api.refresh().catch(() => {}); // сервердегі көшірме ескірсе ғана жұмыс істейді
        await prefsStore.ready();
        const raw = await AsyncStorage.getItem('offline.v1');
        if (!raw || !prefsStore.get().autoData) return;
        if ((await api.manifest()).version > JSON.parse(raw).version) await offlineStore.download();
      } catch { /* келесі ашылғанда қайталанады */ }
    }, 4000);
    return () => clearTimeout(timer);
  }, []);
  if (!loaded) return null;
  const desktopFrame = Platform.OS === 'web' && winW > 520;
  const appTree = (
    <GestureHandlerRootView style={{ flex: 1, width: '100%', overflow: 'hidden', backgroundColor: c.bgBase }}>
      <SafeAreaProvider>
        <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
        {/* Slot емес, Stack: жаңа бет табтардың үстінен ашылады, артқа қайтқанда бұрынғы таб сол күйінде тұрады (Патша, 2026-12-29). */}
        <Stack screenOptions={{ headerShown: false, animation: 'slide_from_right', animationDuration: 220, contentStyle: { backgroundColor: c.bgBase } }}>
          <Stack.Screen name="(tabs)" options={{ animation: 'none' }} />
          <Stack.Screen name="index" options={{ animation: 'none' }} />
          <Stack.Screen name="login" options={{ animation: 'fade' }} />
          <Stack.Screen name="telegram" />
          <Stack.Screen name="tglogin" options={{ animation: 'fade' }} />
          <Stack.Screen name="place" />
        </Stack>
        <OverlayHost />
        <UpdateGate />
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
  if (desktopFrame) {
    return (
      <View
        style={{
          flex: 1,
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: scheme === 'dark' ? '#070A09' : '#ECEFEA',
          paddingVertical: 16,
        }}
      >
        <View
          style={{
            flex: 1,
            width: '100%',
            maxWidth: 430,
            maxHeight: 920,
            borderRadius: 28,
            overflow: 'hidden',
            borderWidth: 1,
            borderColor: c.borderDefault,
            backgroundColor: c.bgBase,
            boxShadow: scheme === 'dark' ? '0 24px 64px rgba(0,0,0,0.55)' : '0 20px 60px rgba(15,23,20,0.12)',
          }}
        >
          {appTree}
        </View>
      </View>
    );
  }
  return appTree;
}
