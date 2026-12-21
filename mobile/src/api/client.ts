// Мобильді API клиенті (Cloud Function `mobile_api`). Базалық URL — ортадан.
// Әдепкі — сынақ функциясы (Antigravity деплойы); өндіріске шығарғанда EXPO_PUBLIC_API_BASE арқылы ауыстырылады.
const BASE = process.env.EXPO_PUBLIC_API_BASE ?? 'https://halal-mobile-api-test-aemuxkh4bq-uc.a.run.app';
export const APP_SCHEMA = 1;

async function get<T>(path: string, params: Record<string, string | number> = {}): Promise<T> {
  const qs = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();
  const res = await fetch(`${BASE}${path}${qs ? `?${qs}` : ''}`, { headers: { 'X-App-Schema': String(APP_SCHEMA) } });
  if (res.status === 426) throw new Error('update_required');
  if (!res.ok) throw new Error(`api_${res.status}`);
  return res.json() as Promise<T>;
}

export type ApiItem =
  | { kind: 'company'; id: string; title: string; status: 'active' | 'expired' | 'revoked' | 'unknown'; date_end: string; region: string; address: string; lat: number | null; lon: number | null }
  | { kind: 'additive'; id: string; title: string; name: string; info: string; status: 'halal' | 'haram' | 'doubtful' };

export type ApiPlace = { id: string; title: string; address: string; region: string; status: 'active' | 'expired'; date_end: string; lat: number; lon: number; distance_m: number };

export const api = {
  places: (lat: number, lon: number, radius_km: number, limit = 3) => get<{ count: number; items: ApiPlace[] }>('/v1/places', { lat, lon, radius_km, limit }),
  search: (q: string) => get<{ query: string; count: number; items: ApiItem[] }>('/v1/search', { q }),
  barcode: (code: string) => get<{ barcode: string; match: 'none' | 'possible'; candidates: ApiItem[]; disclaimer: string }>(`/v1/barcode/${code}`),
  manifest: () => get<{ version: number; schema_version: number }>('/v1/sync/manifest'),
  delta: (since: number) => get<Record<string, unknown>>('/v1/sync/delta', { since }),
};
