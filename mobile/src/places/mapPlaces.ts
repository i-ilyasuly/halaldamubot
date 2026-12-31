import { ApiPlace } from '../api/client';
import { daysLeft } from '../components/cardModel';
import { t } from '../i18n';
import { branchParts, rowAddress, shortAddress } from './address';
import { cleanBrandTitle } from './detail/model';
import { PlaceItem } from './PlacesParts';
import { PlaceDetail } from './store';

/** approx — нүкте шамамен (көрші үй): «≈ 1,2 км». */
export const fmtDist = (m: number, approx = false) => (approx ? '≈ ' : '') + (m < 1000 ? t('place.m', { n: m }) : t('place.km', { n: (m / 1000).toFixed(1).replace('.', ',') }));
/** Жаяу уақыты, минут аралығымен. m — тура сызық; көше бойымен жол одан шамамен 1,3 есе ұзын, адам сағатына 4,5 км жүреді,
 *  бағдаршам мен айналма жол алдын ала белгісіз. Сондықтан дәл сан емес, бес минуттық аралық айтылады (Патша, 2026-12-29). */
export function walkSpan(m: number): { from: number; to: number } | 'few' | 'far' {
  const real = (m * 1.3) / 75;
  if (real <= 5) return 'few';
  if (real > 45) return 'far';
  const from = Math.floor(real / 5) * 5;
  return { from, to: from + 5 };
}
const walkShort = (m: number) => { const w = walkSpan(m); return w === 'far' ? '' : w === 'few' ? t('place.walkFew') : t('place.walk', { n: `${w.from}–${w.to}` }); };
/** Сөйлемде метрі елуге дейін дөңгелектенеді: тура сызық бәрібір шамамен. */
export const aboutDist = (m: number) => fmtDist(m < 1000 ? Math.max(50, Math.round(m / 50) * 50) : m);

/** branch — бір желінің филиалдары ғана тұрған тізім: көшесінен кейін филиалдың аты да жазылады. */
export function toPlaceItem(p: ApiPlace, now: Date = new Date(), branch = false): PlaceItem {
  const left = daysLeft(p.date_end, now);
  const soon = p.status === 'active' && left !== null && left <= 30;
  const at = branchParts(p.address || p.region);
  const title = cleanBrandTitle(p.title) || p.title;
  return {
    id: p.id, title, sub: [p.distance_m === null ? '' : fmtDist(p.distance_m, p.approx), rowAddress(p.address || p.region), branch ? at.name : ''].filter(Boolean).join(' · '), // қашықтық алда: кесіліп қалмауы керек
    tone: p.status === 'revoked' ? 'haram' : p.status === 'expired' ? 'expired' : soon ? 'warn' : 'halal',
    lat: p.lat ?? undefined, lon: p.lon ?? undefined,
  };
}
export function toPlaceDetail(p: ApiPlace, now: Date = new Date()): PlaceDetail {
  const it = toPlaceItem(p, now);
  const end = p.status === 'revoked' ? '' : p.date_end; // тоқтатылған сертификаттың жазулы күні ештеңені білдірмейді
  const tags = [p.title !== it.title ? p.title : '', p.tags || ''].filter(Boolean).join(', ') || undefined;
  return { id: p.id, title: it.title, subtitle: p.lat === null ? `${p.address || p.region} · ${t('map.noPoint')}` : p.distance_m === null ? shortAddress(p.address || p.region) : [fmtDist(p.distance_m, p.approx), walkShort(p.distance_m), shortAddress(p.address || p.region)].filter(Boolean).join(' · '), cert: it.tone === 'haram' ? t('card.revoked') : it.tone === 'expired' ? t('card.expiredSub', { d: end }) : end ? t('place.cert', { d: end }) : '', tone: it.tone, badge: t(it.tone === 'haram' ? 'status.stopped' : it.tone === 'expired' ? 'status.expired' : it.tone === 'warn' ? 'status.soon' : 'card.halal'), lat: p.lat ?? undefined, lon: p.lon ?? undefined, address: p.address || p.region, image: p.image_url || undefined, until: end ? t('place.until', { d: end }) : undefined, category: p.category ?? 'other', tags, dist: p.distance_m === null ? undefined : fmtDist(p.distance_m, p.approx), m: p.distance_m ?? undefined };
}
