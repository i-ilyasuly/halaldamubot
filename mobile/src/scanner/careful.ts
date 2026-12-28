import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, Verdict } from '../api/client';

// Тауарларының бәрі бірдей расталмаған брендтер. Телефон брендті интернетсіз де таниды, сондықтан тізім телефонда да тұрады.
const KEY = 'careful.v1';
const FRESH_MS = 3600_000;
let list: Record<string, Verdict> = {};
let at = 0;
let kept: Promise<void> | null = null;

export const careful = {
  of: (id: string): Verdict | undefined => list[id.replace(/^c_|#.*$/g, '')],
  refresh: async () => {
    kept ??= AsyncStorage.getItem(KEY).then((s) => { if (s && !at) list = JSON.parse(s); }).catch(() => {});
    if (Date.now() - at < FRESH_MS) return;
    try {
      list = (await api.brands()).careful;
      at = Date.now();
      AsyncStorage.setItem(KEY, JSON.stringify(list)).catch(() => {});
    } catch { /* интернет жоқ: телефондағысы қолданылады */ }
  },
};
