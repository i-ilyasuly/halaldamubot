import { Linking, Share } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import type { PlaceDetail } from './store';

const query = (p: PlaceDetail) =>
  typeof p.lat === 'number' && typeof p.lon === 'number' ? `${p.lat},${p.lon}` : (p.address || p.title).replace(/^(ҚР|РК|КР),\s*/i, '').replace(/[.;:\s]+$/, '');

const hasPoint = (p: PlaceDetail) => typeof p.lat === 'number' && typeof p.lon === 'number';

// 2GIS-тің ашық сілтемесі (кілт керек емес): телефонда 2GIS қосымшасы, болмаса браузер ашылады. Реті: lon,lat.
export const routeUrl = (p: PlaceDetail) =>
  hasPoint(p) ? `https://2gis.kz/routeSearch/rsType/car/to/${p.lon},${p.lat}` : `https://2gis.kz/search/${encodeURIComponent(query(p))}`;
export const yandexRouteUrl = (p: PlaceDetail) =>
  hasPoint(p) ? `https://yandex.kz/maps/?rtext=~${p.lat},${p.lon}&rtt=auto` : `https://yandex.kz/maps/?text=${encodeURIComponent(query(p))}`;
export const googleRouteUrl = (p: PlaceDetail) =>
  hasPoint(p) ? `https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lon}` : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query(p))}`;
export const placeUrl = (p: PlaceDetail) =>
  hasPoint(p) ? `https://2gis.kz/geo/${p.lon},${p.lat}` : `https://2gis.kz/search/${encodeURIComponent(query(p))}`;

// Бөлісу мәтініне қашықтық пен пайдаланушының орналасуы ӘДЕЙІ кірмейді.
export const shareText = (p: PlaceDetail) => [`${p.title} — ${p.badge}`, p.address, p.cert, placeUrl(p)].filter(Boolean).join('\n');

export type RouteApp = '2gis' | 'yandex' | 'google';
export async function openRoute(p: PlaceDetail, app: RouteApp = '2gis'): Promise<boolean> {
  const url = app === 'yandex' ? yandexRouteUrl(p) : app === 'google' ? googleRouteUrl(p) : routeUrl(p);
  try { await Linking.openURL(url); return true; } catch { return false; }
}
// 'copied' — жүйенің бөлісу терезесі ашылмаса (кей браузерлер), мәтін көшіріледі.
export async function sharePlace(p: PlaceDetail): Promise<'shared' | 'copied' | 'failed'> {
  const message = shareText(p);
  try { await Share.share({ message }); return 'shared'; }
  catch (e) {
    if ((e as { name?: string })?.name === 'AbortError') return 'shared'; // пайдаланушы өзі жапты
    try { await Clipboard.setStringAsync(message); return 'copied'; } catch { return 'failed'; }
  }
}
