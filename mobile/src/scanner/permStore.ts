import { Platform } from 'react-native';

// Камера рұқсаты бас тартылған ба — таб-барға (қалқымалы таблетка емес, қарапайым) хабарлау үшін.
// Вебте (тек салыстыру үшін): ?demo=scan-denied.
let denied = Platform.OS === 'web' && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === 'scan-denied';
const subs = new Set<() => void>();
export const permStore = {
  get: () => denied,
  set: (v: boolean) => { if (v !== denied) { denied = v; subs.forEach((f) => f()); } },
  subscribe: (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; },
};
