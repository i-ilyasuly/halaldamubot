import { ApiPlace } from '../api/client';
import { daysLeft } from '../components/cardModel';
import { t } from '../i18n';
import { PlaceItem } from './PlacesParts';
import { PlaceDetail } from './store';

export const fmtDist = (m: number) => (m < 1000 ? t('place.m', { n: m }) : t('place.km', { n: (m / 1000).toFixed(1).replace('.', ',') }));
const walkMin = (m: number) => Math.max(1, Math.round(m / 80));

export function toPlaceItem(p: ApiPlace, now: Date = new Date()): PlaceItem {
  const left = daysLeft(p.date_end, now);
  const soon = p.status === 'active' && left !== null && left <= 30;
  return {
    id: p.id, title: p.title, sub: [p.address || p.region, p.distance_m === null ? '' : fmtDist(p.distance_m)].filter(Boolean).join(' · '),
    tone: p.status === 'expired' ? 'expired' : soon ? 'warn' : 'halal',
    badge: p.status === 'expired' ? t('scan.expired') : soon ? t('place.badgeSoon') : t('scan.halal'),
    lat: p.lat ?? undefined, lon: p.lon ?? undefined,
  };
}
export function toPlaceDetail(p: ApiPlace, now: Date = new Date()): PlaceDetail {
  const it = toPlaceItem(p, now);
  return { id: p.id, title: p.title, subtitle: p.distance_m === null ? `${p.address || p.region} · ${t('map.noPoint')}` : `${p.address || p.region} · ${fmtDist(p.distance_m)} · ${t('place.walk', { n: walkMin(p.distance_m) })}`, cert: p.date_end ? t('place.cert', { d: p.date_end }) : '', tone: it.tone, badge: it.badge, lat: p.lat ?? undefined, lon: p.lon ?? undefined, address: p.address || p.region, image: p.image_url || undefined, until: p.date_end ? t('place.until', { d: p.date_end }) : undefined, category: p.category ?? 'other', dist: p.distance_m === null ? undefined : fmtDist(p.distance_m) };
}
