import React, { useEffect, useState } from 'react';
import { AppState } from 'react-native';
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
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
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
}
