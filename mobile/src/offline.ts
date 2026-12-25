// Офлайн база: ҚМДБ дерегі телефонға жүктеледі, интернет үзілгенде іздеу содан жүреді.
import { Platform } from 'react-native';
import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { File, Paths } from 'expo-file-system';
import { api, ApiItem } from './api/client';

export type OfflineMeta = { version: number; savedAt: number; companies: number; ingredients: number; bytes: number };
type Row = { k: string; data: Record<string, any> };

const KEY = 'offline.v1';
const supported = Platform.OS !== 'web';
const file = () => new File(Paths.document, 'offline-base.json');
let meta: OfflineMeta | null = null;
let loaded = false;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());
function load() {
  if (loaded) return;
  loaded = true;
  AsyncStorage.getItem(KEY).then((s) => { if (s) { meta = JSON.parse(s); emit(); } }).catch(() => {});
}

export const offlineStore = {
  supported,
  get: () => meta,
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
  async download(): Promise<void> {
    const [c, i] = await Promise.all([api.snapshot('companies'), api.snapshot('ingredients')]);
    const text = JSON.stringify({ companies: c.items, ingredients: i.items });
    const f = file();
    if (!f.exists) f.create();
    f.write(text);
    meta = { version: c.version, savedAt: Date.now(), companies: c.items.length, ingredients: i.items.length, bytes: new TextEncoder().encode(text).length };
    emit();
    await AsyncStorage.setItem(KEY, JSON.stringify(meta));
  },
  async remove(): Promise<void> {
    try { if (supported && file().exists) file().delete(); } catch { /* файл жоқ */ }
    meta = null;
    emit();
    await AsyncStorage.removeItem(KEY);
  },
};
export const useOffline = () => useSyncExternalStore(offlineStore.subscribe, offlineStore.get, offlineStore.get);

export type BaseItem = ApiItem & { image_url?: string };
const toCompany = (r: Row): BaseItem => ({
  kind: 'company', id: r.k, title: r.data.title ?? '', status: r.data.status === 'active' ? 'active' : r.data.status === 'expired' ? 'expired' : 'unknown',
  date_end: r.data.certificate_date_end ?? '', region: r.data.region_name ?? '', address: r.data.address ?? '', lat: r.data.lat ?? null, lon: r.data.lon ?? null,
  image_url: r.data.image_url || undefined,
});

/** Сканерге: базадағы барлық мекеме (телефондағы файлдан). База жүктелмеген болса — null. */
export async function loadCompanies(): Promise<BaseItem[] | null> {
  if (!supported) return null;
  try {
    if (!file().exists) return null;
    return (JSON.parse(await file().text()) as { companies: Row[] }).companies.map(toCompany);
  } catch { return null; }
}

const norm = (s: unknown) => String(s ?? '').toLowerCase().replace(/[«»"'\-\s]+/g, '');

/** Атауы бойынша қарапайым іздеу. База жүктелмеген болса — null. */
export async function searchOffline(q: string): Promise<ApiItem[] | null> {
  if (!supported) return null;
  try {
    if (!file().exists) return null;
    const db = JSON.parse(await file().text()) as { companies: Row[]; ingredients: Row[] };
    const needle = norm(q);
    if (needle.length < 2) return [];
    const code = needle.replace(/^е/, 'e');
    const additives: ApiItem[] = db.ingredients
      .filter((r) => norm(r.data.title).replace(/^е/, 'e') === code || norm(r.data.name).includes(needle))
      .map((r) => {
        const st = String(r.data.status?.name ?? '');
        return { kind: 'additive', id: r.k, title: r.data.title ?? '', name: r.data.name ?? '', info: '', status: st.includes('Халяль') || st.includes('Рұқсат') ? 'halal' : st.includes('Харам') ? 'haram' : 'doubtful' };
      });
    const companies: ApiItem[] = db.companies
      .filter((r) => norm(r.data.title).includes(needle) || norm(r.data.title_ru).includes(needle) || norm(r.data.legal_name).includes(needle))
      .map(toCompany);
    return [...additives, ...companies].slice(0, 10);
  } catch { return null; }
}
