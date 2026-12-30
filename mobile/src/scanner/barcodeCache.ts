import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, ApiProduct } from '../api/client';

// Зерттелген штрих-кодтардың офлайн кэші: дүкен ішінде интернет әлсіз болса да 0 мс-та жауап береді.
const KEY = 'barcodes.v1';
const FRESH_MS = 6 * 3600_000;
let map: Record<string, ApiProduct> = {};
let at = 0;
let kept: Promise<void> | null = null;

const norm = (code: string) => code.replace(/\D+/g, '');

export const barcodeCache = {
  get: (raw: string): ApiProduct | undefined => {
    const code = norm(raw);
    if (!code) return undefined;
    return map[code] ?? map[code.length === 12 ? `0${code}` : code.replace(/^0+/, '').padStart(12, '0')];
  },
  put: (code: string, p: ApiProduct) => {
    const k = norm(code);
    if (!k) return;
    map = { ...map, [k]: p };
    AsyncStorage.setItem(KEY, JSON.stringify(map)).catch(() => {});
  },
  refresh: async () => {
    kept ??= AsyncStorage.getItem(KEY).then((s) => { if (s && !at) map = JSON.parse(s); }).catch(() => {});
    await kept;
    if (Date.now() - at < FRESH_MS) return;
    try {
      const res = await api.barcodes();
      if (res.barcodes && Object.keys(res.barcodes).length) {
        map = { ...map, ...res.barcodes };
        at = Date.now();
        AsyncStorage.setItem(KEY, JSON.stringify(map)).catch(() => {});
      }
    } catch { /* интернет жоқ: телефондағы кэш қолданылады */ }
  },
};
