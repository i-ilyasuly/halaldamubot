import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import type { Tone } from '../components/AnswerCard';
import type { StatusKind } from '../theme/glyphs';

// «Сақталғандар»: тек осы телефонда сақталады (серверге жіберілмейді).
export type SavedItem = { key: string; group: 'product' | 'place'; title: string; sub: string; badge: string; tone: Tone; kind?: StatusKind };
const KEY = 'saved.v1';
let items: SavedItem[] = [];
let loaded = false;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

function load() {
  if (loaded) return;
  loaded = true;
  AsyncStorage.getItem(KEY).then((s) => {
    if (!s) return;
    const old = JSON.parse(s) as SavedItem[];
    // Жүктелгенше қосылғандары жоғалмасын.
    items = [...items, ...old.filter((o) => !items.some((n) => n.key === o.key))];
    emit();
  }).catch(() => {});
}
function set(next: SavedItem[]) {
  items = next;
  emit();
  AsyncStorage.setItem(KEY, JSON.stringify(next)).catch(() => {});
}
export const savedStore = {
  get: () => items,
  add: (i: SavedItem) => { load(); set([i, ...items.filter((x) => x.key !== i.key)]); },
  remove: (key: string) => set(items.filter((x) => x.key !== key)),
  seed: (v: SavedItem[]) => { loaded = true; items = v; emit(); },
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
};
export const useSaved = () => useSyncExternalStore(savedStore.subscribe, savedStore.get, savedStore.get);
