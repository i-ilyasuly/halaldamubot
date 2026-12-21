import React from 'react';
import { View } from 'react-native';

// Бүкіл экранның үстінен (таб-барды қоса) шығатын қабат: хабарлау беті сияқты.
let node: React.ReactNode = null;
const subs = new Set<() => void>();
export const overlayStore = {
  get: () => node,
  set: (n: React.ReactNode) => { node = n; subs.forEach((f) => f()); },
  subscribe: (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; },
};

export function OverlayHost() {
  const n = React.useSyncExternalStore(overlayStore.subscribe, overlayStore.get);
  if (!n) return null;
  return <View pointerEvents="box-none" style={{ position: 'absolute', inset: 0, zIndex: 100 }}>{n}</View>;
}
