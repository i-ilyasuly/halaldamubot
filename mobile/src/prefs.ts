import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { detectLang, Lang, setLang } from './i18n';
import { AccentId, DEFAULT_ACCENT, resolveAccent } from './theme/palette';

// Пайдаланушы баптаулары — тек осы телефонда.
// city — чат жауабына керек қала (орналасудан өзі де анықталады); area — профильде қолмен таңдалғаны: картада соның ғана
// мекемелері тұрады (Патша, 2026-12-29). '' — телефонның орны бойынша, ALL_KZ — бүкіл Қазақстан.
// textSize — чаттағы сұрақ пен жауаптың өлшемі, пайызбен (Патша, 2026-12-29).
// snow — чаттағы қар; null — әлі ешкім баспаған: телефонда қозғалыс азайтылмаған болса, жауып тұрады.
// accent — пайдаланушы таңдаған қосымшаның акцент түсі (green | blue | amber | rose | mono | ramadan).
// haptics — тактильді діріл (әдепкісі қосулы; Профильден өшіруге болады).
export type Prefs = { lang: Lang; theme: 'system' | 'light' | 'dark'; accent: AccentId; city: string; area: string; name: string; autoData: boolean; snow: boolean | null; textSize: number; haptics: boolean };
export const ALL_KZ = '*';
const KEY = 'prefs.v1';
const initial = (): Prefs => ({ lang: detectLang(), theme: 'system', accent: DEFAULT_ACCENT, city: '', area: '', name: '', autoData: true, snow: null, textSize: 100, haptics: true });
let prefs: Prefs = initial();
let loading: Promise<void> | null = null;
let touched: Partial<Prefs> = {};
const subs = new Set<() => void>();
const apply = (next: Prefs) => { prefs = { ...next, accent: resolveAccent(next.accent) }; setLang(prefs.lang); subs.forEach((f) => f()); };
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
