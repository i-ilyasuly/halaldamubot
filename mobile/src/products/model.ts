import type { ApiProduct } from '../api/client';
import type { Tone } from '../components/AnswerCard';
import type { IconName } from '../components/Icon';
import { daysLeft } from '../components/cardModel';
import { getLang, Key, t } from '../i18n';

export type ProductView = { tone: Tone; icon?: IconName; badge: string; short: string; why: string }; // short — тар карточкаға: күні түсіндірмесінде тұр

/** Тауардың мәртебесі экранда. «Халал» деген сөз тек ҚМДБ сертификаты дәл осы тауарға не мейрамханаға қатысты болса жазылады. */
export function productView(p: ApiProduct, now: Date = new Date()): ProductView {
  const why = t(`prod.${p.status}Why` as Key, { d: p.until });
  if (p.status === 'listed' || p.status === 'restaurant') {
    const n = daysLeft(p.until, now);
    if (n !== null && n < 0) return { tone: 'expired', icon: 'clock12', badge: t('prod.expired', { d: p.until }), short: t('scan.expired'), why: t('prod.expiredWhy', { d: p.until }) }; // жауап ескіріп қалған чатта
    return n !== null && n <= 30 ? { tone: 'warn', icon: 'clock12', badge: t('prod.soon', { n }), short: t('scan.soonLong'), why } : { tone: 'halal', icon: 'check12', badge: t('prod.listed', { d: p.until }), short: t('scan.halal'), why };
  }
  if (p.status === 'expired') return { tone: 'expired', icon: 'clock12', badge: t('prod.expired', { d: p.until }), short: t('scan.expired'), why };
  const badge = t(`prod.${p.status}` as Key);
  if (p.status === 'pork') return { tone: 'haram', badge, short: badge, why };
  return { tone: p.status === 'unlisted' || p.status === 'unclear' ? 'doubt' : 'unknown', badge, short: p.status === 'unlisted' ? t('prod.unlistedShort') : badge, why };
}

export const photo = (url: string, size: 320 | 1080) => `${url}_${size}.webp`;
/** «Natige · 900 г · 450 ₸» */
export const productSub = (p: ApiProduct) => [p.org_title, p.weight, p.price].filter(Boolean).join(' · ');
/** Ескертпесі қазақша жазылған: орысша экранда көрсетілмейді. */
export const productNote = (p: ApiProduct) => (getLang() === 'ru' ? '' : p.note);
/** Чатта сұралатын атауы: мекемесімен бірге, әйтпесе аттас басқа тауар табылуы мүмкін. */
export const productAsk = (p: ApiProduct) => `${p.org_title.split(/[,(]/)[0].trim()}: ${p.name}`;
