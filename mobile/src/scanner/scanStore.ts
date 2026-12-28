import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

// Сканерлеу тарихы — тек осы телефонда.
export type ScanTone = 'halal' | 'soon' | 'expired' | 'missing' | 'check' | 'pork';
export type ScanRecord = { code: string; at: number; title: string; tone: ScanTone };
const KEY = 'scans.v1';
let items: ScanRecord[] = [];
let view: 'camera' | 'history' = 'camera'; // сканер табын қайта басқанда ауысады
let loaded = false;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());
function load() {
  if (loaded) return;
  loaded = true;
  AsyncStorage.getItem(KEY).then((s) => {
    if (!s) return;
    const old = JSON.parse(s) as ScanRecord[];
    items = [...items, ...old.filter((o) => !items.some((n) => n.code === o.code))];
    emit();
  }).catch(() => {});
}
export const scanStore = {
  add: (r: ScanRecord) => {
    load();
    items = [r, ...items.filter((x) => x.code !== r.code)].slice(0, 200);
    emit();
    AsyncStorage.setItem(KEY, JSON.stringify(items)).catch(() => {});
  },
  get: () => items,
  clear: () => { items = []; view = 'camera'; emit(); },
  getView: () => view,
  setView: (v: 'camera' | 'history') => { view = v; emit(); },
  toggleView: () => { view = view === 'camera' ? 'history' : 'camera'; emit(); },
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
};
export const useScanView = () => useSyncExternalStore(scanStore.subscribe, scanStore.getView, scanStore.getView);
export const useScans = () => useSyncExternalStore(scanStore.subscribe, scanStore.get, scanStore.get);
