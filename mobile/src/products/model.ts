import type { ApiProduct } from '../api/client';
import type { StatusKind } from '../theme/glyphs';
import { daysLeft } from '../components/cardModel';
import { getLang, Key, t } from '../i18n';
import { cleanBrandTitle } from '../places/detail/model';

export type ProductView = { kind: StatusKind; badge: string; short: string; why: string }; // short — тар карточкаға: күні түсіндірмесінде тұр

/** Тауардың мәртебесі экранда. «Халал» деген сөз тек ҚМДБ сертификаты дәл осы тауарға не мейрамханаға қатысты болса жазылады. */
export function productView(p: ApiProduct, now: Date = new Date()): ProductView {
  const why = t(`prod.${p.status}Why` as Key, { d: p.until });
  if (p.status === 'listed' || p.status === 'restaurant') {
    const n = daysLeft(p.until, now);
    if (n !== null && n < 0) return { kind: 'expired', badge: t('prod.expired', { d: p.until }), short: t('scan.expired'), why: t('prod.expiredWhy', { d: p.until }) }; // жауап ескіріп қалған чатта
    return n !== null && n <= 30 ? { kind: 'soon', badge: t('prod.soon', { n }), short: t('scan.soonLong'), why } : { kind: 'active', badge: t('prod.listed', { d: p.until }), short: t('scan.halal'), why };
  }
  if (p.status === 'expired') return { kind: 'expired', badge: t('prod.expired', { d: p.until }), short: t('scan.expired'), why };
  if (p.status === 'water') return { kind: 'allowed', badge: t('prod.water'), short: t('prod.waterShort'), why };
  const badge = t(`prod.${p.status}` as Key);
  if (p.status === 'pork') return { kind: 'haram', badge, short: badge, why };
  return { kind: p.status === 'unlisted' || p.status === 'unclear' ? 'doubt' : 'none', badge, short: p.status === 'unlisted' ? t('prod.unlistedShort') : badge, why };
}

export const photo = (url: string, size: 320 | 1080) =>
  /\.(webp|jpe?g|png)(\?.*)?$/i.test(url) ? url : `${url}_${size}.webp`;
/** «Natige · 900 г» (баға көрсетілмейді) */
export const productSub = (p: ApiProduct) => [cleanBrandTitle(p.org_title) || p.org_title, p.weight].filter(Boolean).join(' · ');
/** Ескертпесі қазақша жазылған: орысша экранда көрсетілмейді. */
export const productNote = (p: ApiProduct) => (getLang() === 'ru' ? '' : p.note);
/** Чатта сұралатын атауы: мекемесімен бірге, әйтпесе аттас басқа тауар табылуы мүмкін. */
export const productAsk = (p: ApiProduct) => {
  const brand = cleanBrandTitle(p.org_title) || p.org_title.trim();
  return brand && !p.name.toLowerCase().includes(brand.toLowerCase()) ? `${brand}: ${p.name}` : p.name;
};
