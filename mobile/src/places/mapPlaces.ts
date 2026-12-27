import { ApiPlace } from '../api/client';
import { daysLeft } from '../components/cardModel';
import { t } from '../i18n';
import { branchParts, rowAddress, shortAddress } from './address';
import { PlaceItem } from './PlacesParts';
import { PlaceDetail } from './store';

/** approx — нүкте шамамен (көрші үй): «≈ 1,2 км». */
export const fmtDist = (m: number, approx = false) => (approx ? '≈ ' : '') + (m < 1000 ? t('place.m', { n: m }) : t('place.km', { n: (m / 1000).toFixed(1).replace('.', ',') }));
export const walkMin = (m: number) => Math.max(1, Math.round(m / 80));

/** branch — бір желінің филиалдары ғана тұрған тізім: атаудың орнына көшесі жазылады. */
export function toPlaceItem(p: ApiPlace, now: Date = new Date(), branch = false): PlaceItem {
  const left = daysLeft(p.date_end, now);
  const soon = p.status === 'active' && left !== null && left <= 30;
  const at = branchParts(p.address || p.region);
  return {
    id: p.id, title: branch ? at.street : p.title, sub: [p.distance_m === null ? '' : fmtDist(p.distance_m, p.approx), branch ? at.name : rowAddress(p.address || p.region)].filter(Boolean).join(' · '), // қашықтық алда: кесіліп қалмауы керек
    tone: p.status === 'expired' ? 'expired' : soon ? 'warn' : 'halal',
    badge: p.status === 'expired' ? t('scan.expired') : soon ? t('place.badgeSoon') : t('scan.halal'),
    lat: p.lat ?? undefined, lon: p.lon ?? undefined,
  };
}
export function toPlaceDetail(p: ApiPlace, now: Date = new Date()): PlaceDetail {
  const it = toPlaceItem(p, now);
  return { id: p.id, title: p.title, subtitle: p.distance_m === null ? `${p.address || p.region} · ${t('map.noPoint')}` : [fmtDist(p.distance_m, p.approx), p.distance_m <= 5000 ? t('place.walk', { n: walkMin(p.distance_m) }) : '', shortAddress(p.address || p.region)].filter(Boolean).join(' · '), cert: p.date_end ? t('place.cert', { d: p.date_end }) : '', tone: it.tone, badge: it.badge, lat: p.lat ?? undefined, lon: p.lon ?? undefined, address: p.address || p.region, image: p.image_url || undefined, until: p.date_end ? t('place.until', { d: p.date_end }) : undefined, category: p.category ?? 'other', dist: p.distance_m === null ? undefined : fmtDist(p.distance_m, p.approx) };
}
