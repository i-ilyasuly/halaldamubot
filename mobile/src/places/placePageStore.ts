import { api, ApiOrgDetail } from '../api/client';
import type { PlaceDetail } from './store';

/**
 * Ашылған мекеме бетінің дерегі мен 0 мс кэші.
 * Карта карточкасынан кіргенде seed арқылы бет бірден салынады, ал /v1/org жауабы үстінен толықтырады.
 */
let currentSeed: PlaceDetail | null = null;
const detailCache = new Map<string, { at: number; data: ApiOrgDetail }>();
const TTL_MS = 5 * 60 * 1000;

export const placePageStore = {
  seed: () => currentSeed,
  open: (p: PlaceDetail) => {
    currentSeed = p;
  },
  cached: (id: string, lang: 'kz' | 'ru'): ApiOrgDetail | null => {
    const hit = detailCache.get(`${id}|${lang}`);
    if (!hit) return null;
    if (Date.now() - hit.at > TTL_MS) {
      detailCache.delete(`${id}|${lang}`);
      return null;
    }
    return hit.data;
  },
  fetch: async (id: string, lang: 'kz' | 'ru', city = ''): Promise<ApiOrgDetail> => {
    const cached = placePageStore.cached(id, lang);
    if (cached) return cached;
    const data = await api.org(id, lang, city);
    if (detailCache.size >= 40) {
      const first = detailCache.keys().next().value;
      if (first) detailCache.delete(first);
    }
    detailCache.set(`${id}|${lang}`, { at: Date.now(), data });
    return data;
  },
};
