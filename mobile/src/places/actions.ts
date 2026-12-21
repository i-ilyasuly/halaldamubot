import { Linking, Share } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import type { PlaceDetail } from './store';

const query = (p: PlaceDetail) =>
  typeof p.lat === 'number' && typeof p.lon === 'number' ? `${p.lat},${p.lon}` : [p.title, p.address].filter(Boolean).join(', ');

// Google Maps-тың ашық сілтемесі (кілт керек емес): телефонда Maps қосымшасы, болмаса браузер ашылады.
export const routeUrl = (p: PlaceDetail) => `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(query(p))}`;
export const placeUrl = (p: PlaceDetail) => `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query(p))}`;

// Бөлісу мәтініне қашықтық пен пайдаланушының орналасуы ӘДЕЙІ кірмейді.
export const shareText = (p: PlaceDetail) => [`${p.title} — ${p.badge}`, p.address, p.cert, placeUrl(p)].filter(Boolean).join('\n');

export async function openRoute(p: PlaceDetail): Promise<boolean> {
  try { await Linking.openURL(routeUrl(p)); return true; } catch { return false; }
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
