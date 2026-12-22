import React from 'react';
import { Slot } from 'expo-router';
import { useFonts } from 'expo-font';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { StatusBar } from 'expo-status-bar';
import { fontAssets } from '../src/theme/fonts';
import { useTheme } from '../src/theme/useTheme';
import { OverlayHost } from '../src/menu/overlayStore';

export default function RootLayout() {
  const [loaded] = useFonts(fontAssets);
  const { scheme } = useTheme();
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
