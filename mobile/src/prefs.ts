import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { detectLang, Lang, setLang } from './i18n';

// Пайдаланушы баптаулары — тек осы телефонда.
export type Prefs = { lang: Lang; theme: 'system' | 'light' | 'dark'; city: string; name: string; autoData: boolean };
const KEY = 'prefs.v1';
const initial = (): Prefs => ({ lang: detectLang(), theme: 'system', city: '', name: '', autoData: true });
let prefs: Prefs = initial();
let loading: Promise<void> | null = null;
let touched: Partial<Prefs> = {};
const subs = new Set<() => void>();
const apply = (next: Prefs) => { prefs = next; setLang(next.lang); subs.forEach((f) => f()); };
function load() {
  loading ??= AsyncStorage.getItem(KEY)
    .then((s) => { if (s) apply({ ...prefs, ...(JSON.parse(s) as Partial<Prefs>), ...touched }); })
    .catch(() => {});
  return loading;
}
export const prefsStore = {
  get: () => prefs,
  ready: load,
  set: (p: Partial<Prefs>) => {
    touched = { ...touched, ...p };
    apply({ ...prefs, ...p });
    load().then(() => AsyncStorage.setItem(KEY, JSON.stringify(prefs))).catch(() => {});
  },
  reset: () => { touched = {}; apply(initial()); },
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
};
export const usePrefs = () => useSyncExternalStore(prefsStore.subscribe, prefsStore.get, prefsStore.get);
