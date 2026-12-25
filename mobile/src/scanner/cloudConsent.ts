// Тауардың суретін серверде тануға келісім. Берілмейінше, ешбір сурет телефоннан шықпайды.
import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

export type Consent = 'unknown' | 'yes' | 'later' | null; // null — әлі оқылған жоқ
const KEY = 'scan.cloud.v1';
let value: Consent = null;
let loading = false;
const subs = new Set<() => void>();
const set = (v: Consent) => { value = v; subs.forEach((f) => f()); };
function load() {
  if (loading) return;
  loading = true;
  AsyncStorage.getItem(KEY).then((s) => set(s === 'yes' ? 'yes' : 'unknown')).catch(() => set('unknown'));
}
export const cloudConsent = {
  get: () => value,
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
  answer: (yes: boolean) => { set(yes ? 'yes' : 'later'); if (yes) AsyncStorage.setItem(KEY, 'yes').catch(() => {}); }, // «қазір емес» — қосымша қайта ашылғанда тағы сұралады
};
export const useCloudConsent = () => useSyncExternalStore(cloudConsent.subscribe, cloudConsent.get, cloudConsent.get);
