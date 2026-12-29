import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import type { Tone } from '../components/AnswerCard';
import type { StatusKind } from '../theme/glyphs';

// «Сақталғандар»: тек осы телефонда, әр аккаунтқа бөлек сақталады (серверге жіберілмейді).
export type SavedItem = { key: string; group: 'product' | 'place'; title: string; sub: string; badge: string; tone: Tone; kind?: StatusKind };
let accountKey: string | null = null;
let loadedKey: string | null = null;
let loadGen = 0;
let items: SavedItem[] = [];
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

function load() {
  const k = accountKey;
  if (!k || loadedKey === k) return;
  loadedKey = k;
  const gen = ++loadGen;
  AsyncStorage.getItem(k).then((s) => {
    if (gen !== loadGen || accountKey !== k || !s) return;
    const old = JSON.parse(s) as SavedItem[];
    // Жүктелгенше қосылғандары жоғалмасын.
    items = [...items, ...old.filter((o) => !items.some((n) => n.key === o.key))];
    emit();
  }).catch(() => {});
}
function set(next: SavedItem[]) {
  items = next;
  emit();
  if (accountKey) AsyncStorage.setItem(accountKey, JSON.stringify(next)).catch(() => {});
}
export const savedStore = {
  get: () => items,
  setAccount: (userId: string | null) => {
    const nextKey = userId ? `saved.v2.${userId}` : null;
    if (nextKey === accountKey) return;
    accountKey = nextKey;
    loadedKey = null;
    loadGen++;
    items = [];
    emit();
    if (nextKey) load();
  },
  storageKey: () => accountKey,
  add: (i: SavedItem) => { load(); set([i, ...items.filter((x) => x.key !== i.key)]); },
  remove: (key: string) => set(items.filter((x) => x.key !== key)),
  seed: (v: SavedItem[]) => { loadedKey = accountKey; items = v; emit(); },
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
};
export const useSaved = () => useSyncExternalStore(savedStore.subscribe, savedStore.get, savedStore.get);
