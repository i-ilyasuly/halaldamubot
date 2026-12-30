import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

// Сканерлеу тарихы — тек осы телефонда, әр аккаунтқа бөлек сақталады.
export type ScanTone = 'halal' | 'soon' | 'expired' | 'missing' | 'check' | 'pork';
export type ScanRecord = { code: string; at: number; title: string; tone: ScanTone };
let accountKey: string | null = null;
let loadedKey: string | null = null;
let loadGen = 0;
let items: ScanRecord[] = [];
let view: 'camera' | 'history' = 'camera'; // сканер табын қайта басқанда ауысады
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());
function load() {
  const k = accountKey;
  if (!k || loadedKey === k) return;
  loadedKey = k;
  const gen = ++loadGen;
  AsyncStorage.getItem(k).then((s) => {
    if (gen !== loadGen || accountKey !== k || !s) return;
    const old = JSON.parse(s) as ScanRecord[];
    items = [...items, ...old.filter((o) => !items.some((n) => n.code === o.code))];
    emit();
  }).catch(() => {});
}
export const scanStore = {
  setAccount: (userId: string | null) => {
    const nextKey = userId ? `scans.v2.${userId}` : null;
    if (nextKey === accountKey) return;
    accountKey = nextKey;
    loadedKey = null;
    loadGen++;
    items = [];
    view = 'camera';
    emit();
    if (nextKey) load();
  },
  storageKey: () => accountKey,
  add: (r: ScanRecord) => {
    load();
    items = [r, ...items.filter((x) => x.code !== r.code)].slice(0, 200);
    emit();
    if (accountKey) AsyncStorage.setItem(accountKey, JSON.stringify(items)).catch(() => {});
  },
  get: () => items,
  remove: (code: string) => {
    items = items.filter((x) => x.code !== code);
    emit();
    if (accountKey) AsyncStorage.setItem(accountKey, JSON.stringify(items)).catch(() => {});
  },
  clear: () => {
    items = [];
    view = 'camera';
    emit();
    if (accountKey) AsyncStorage.removeItem(accountKey).catch(() => {});
  },
  getView: () => view,
  setView: (v: 'camera' | 'history') => { view = v; emit(); },
  toggleView: () => { view = view === 'camera' ? 'history' : 'camera'; emit(); },
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
};
export const useScanView = () => useSyncExternalStore(scanStore.subscribe, scanStore.getView, scanStore.getView);
export const useScans = () => useSyncExternalStore(scanStore.subscribe, scanStore.get, scanStore.get);
