import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, Verdict } from '../api/client';

// Тауарларының бәрі бірдей расталмаған брендтер және паспорттардағы қосымша атаулар (алиастар).
const KEY = 'careful.v2';
const FRESH_MS = 3600_000;
let list: Record<string, Verdict> = {};
let aliasMap: Record<string, string[]> = {};
let at = 0;
let kept: Promise<void> | null = null;

export const careful = {
  of: (id: string): Verdict | undefined => list[id.replace(/^c_|#.*$/g, '')],
  aliases: (): Record<string, string[]> => aliasMap,
  refresh: async (): Promise<boolean> => {
    kept ??= AsyncStorage.getItem(KEY).then((s) => {
      if (!s || at) return;
      const d = JSON.parse(s) as { careful?: Record<string, Verdict>; aliases?: Record<string, string[]> };
      if (d.careful) list = d.careful;
      if (d.aliases) aliasMap = d.aliases;
    }).catch(() => {});
    await kept;
    if (Date.now() - at < FRESH_MS) return false;
    try {
      const res = await api.brands();
      list = res.careful ?? {};
      aliasMap = res.aliases ?? {};
      at = Date.now();
      AsyncStorage.setItem(KEY, JSON.stringify({ careful: list, aliases: aliasMap })).catch(() => {});
      return true;
    } catch { /* интернет жоқ: телефондағысы қолданылады */ return false; }
  },
};
