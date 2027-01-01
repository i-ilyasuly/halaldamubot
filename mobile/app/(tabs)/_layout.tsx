// Medeo қосымшасындағыдай: табтар арасы анимациясыз, бірден; беттердің бәрі алдын ала салынады (lazy=false,
// сондықтан карта фонда дайын тұрады); таб-бар экрандардың үстінде, қасиеттері шағын қойма арқылы беріледі.
import React, { useEffect, useSyncExternalStore } from 'react';
import { Platform, View } from 'react-native';
import { Redirect } from 'expo-router';
import { Tabs, type BottomTabBarProps } from 'expo-router/js-tabs';
import { useAuth } from '../../src/auth/authStore';
import { useTheme } from '../../src/theme/useTheme';
import { TabBar, TabName } from '../../src/components/TabBar';
import { chatStore } from '../../src/chat/store';
import { scanStore } from '../../src/scanner/scanStore';

let barProps: BottomTabBarProps | null = null;
const subs = new Set<() => void>();
const barStore = {
  set(p: BottomTabBarProps) { barProps = p; subs.forEach((f) => f()); },
  sub(f: () => void) { subs.add(f); return () => { subs.delete(f); }; },
  get: () => barProps,
};
function Bridge({ p }: { p: BottomTabBarProps }) {
  useEffect(() => { barStore.set(p); }, [p.state]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
const renderBar = (p: BottomTabBarProps) => <Bridge p={p} />;
const OPTIONS = { headerShown: false, animation: 'none', lazy: false } as const;
const ORDER: TabName[] = ['chat', 'scanner', 'places', 'profile'];

function BarHost() {
  const p = useSyncExternalStore(barStore.sub, barStore.get, barStore.get);
  if (!p) return null;
  const routes = ORDER.map((name) => p.state.routes.find((r) => r.name === name)!).filter(Boolean);
  const active = routes.findIndex((r) => r.key === p.state.routes[p.state.index]?.key);
  const onTab = (i: number) => {
    const r = routes[i];
    if (!r) return;
    const e = p.emitter.emit({ type: 'tabPress', target: r.key, canPreventDefault: true });
    // Белсенді табты қайта басу: чат ⇄ чат тарихы, сканер ⇄ сканерлеу тарихы.
    if (i === active) {
      if (r.name === 'chat') chatStore.toggleView();
      if (r.name === 'scanner') scanStore.toggleView();
    } else if (!e.defaultPrevented) p.navigateToTab(r.key);
  };
  return <TabBar names={routes.map((r) => r.name as TabName)} active={active} onTab={onTab} />;
}

export default function TabsLayout() {
  const { c } = useTheme();
  const auth = useAuth();
  if (!auth.ready) return null;
  if (!auth.user && Platform.OS !== 'web') return <Redirect href="/login" />;
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ flex: 1 }}>
        <Tabs screenOptions={OPTIONS} tabBar={renderBar} detachInactiveScreens={false}>
          <Tabs.Screen name="chat" />
          <Tabs.Screen name="scanner" />
          <Tabs.Screen name="places" />
          <Tabs.Screen name="profile" />
        </Tabs>
      </View>
      <BarHost />
    </View>
  );
}
