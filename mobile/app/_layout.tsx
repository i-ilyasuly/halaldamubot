import React, { useEffect } from 'react';
import { AppState } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { prefsStore } from '../src/prefs';
import { offlineStore } from '../src/offline';
import { api, warmUp } from '../src/api/client';
import { Slot } from 'expo-router';
import { useFonts } from 'expo-font';
import * as SplashScreen from 'expo-splash-screen';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { StatusBar } from 'expo-status-bar';
import { fontAssets } from '../src/theme/fonts';
import { useTheme } from '../src/theme/useTheme';
import { OverlayHost } from '../src/menu/overlayStore';

// Логотип қаріптер жүктелгенше тұрады: бос экран жылт етпейді.
SplashScreen.preventAutoHideAsync().catch(() => {});

export default function RootLayout() {
  const [fontsLoaded, fontsFailed] = useFonts(fontAssets);
  const loaded = fontsLoaded || !!fontsFailed; // қаріп жүктелмесе де, қосымша ашыла береді
  useEffect(() => { if (loaded) SplashScreen.hideAsync().catch(() => {}); }, [loaded]);
  const { scheme } = useTheme();
  useEffect(() => {
    warmUp();
    const sub = AppState.addEventListener('change', (s) => { if (s === 'active') warmUp(); });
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
      <Slot />
      <OverlayHost />
    </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
