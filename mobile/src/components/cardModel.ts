import { ApiItem } from '../api/client';
import { CardModel } from './AnswerCard';
import { t } from '../i18n';

// «dd.mm.yyyy» → Date (жергілікті түн ортасы). Қате болса null.
export function parseDate(s: string | undefined): Date | null {
  const m = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(s ?? '');
  return m ? new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1])) : null;
}

export function daysLeft(dateEnd: string | undefined, now: Date = new Date()): number | null {
  const d = parseDate(dateEnd);
  if (!d) return null;
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((d.getTime() - today.getTime()) / 86400000);
}

// API нәтижесі → карточка моделі (қолданушы құрылғысында есептеледі, мерзім ≤30 күн — «таяу»).
export function toCardModel(it: ApiItem, now: Date = new Date()): CardModel {
  if (it.kind === 'additive') {
    const code = it.title;
    const base = { title: it.title, subtitle: `${t('card.additive')}${it.name ? ` · ${it.name}` : ''}` };
    if (it.status === 'haram') {
      return { ...base, tone: 'haram', icon: 'ban', bannerTitle: t('card.haramAdd'), bannerSub: t('card.haramAddSub', { c: code }),
        rows: [{ code, label: it.info || it.name, tone: 'haram' }],
        buttons: [{ label: t('card.askQmdb'), primary: true }, { label: t('card.aboutAdd'), primary: false }] };
    }
    if (it.status === 'doubtful') {
      return { ...base, tone: 'doubt', icon: 'flask', bannerTitle: t('card.doubt'), bannerSub: t('card.doubtSub', { c: code }),
        advice: t('card.doubtAdvice'),
        buttons: [{ label: t('card.askQmdb'), primary: true }, { label: t('card.aboutAdd'), primary: false }] };
    }
    return { ...base, tone: 'halal', icon: 'ok', bannerTitle: t('card.halal'), bannerSub: it.info || t('card.halalSub') };
  }
  const base = { title: it.title, subtitle: `${t('card.company')}${it.region ? ` · ${it.region}` : ''}` };
  if (it.status === 'active') {
    const n = daysLeft(it.date_end, now);
    if (n !== null && n <= 30) {
      return { ...base, tone: 'warn', icon: 'clock', bannerTitle: t('card.soon', { n: Math.max(n, 0) }), bannerSub: t('card.soonSub', { d: it.date_end }),
        advice: t('card.soonAdvice'), buttons: [{ label: t('card.remind'), primary: true }] };
    }
    return { ...base, tone: 'halal', icon: 'ok', bannerTitle: t('card.halal'), bannerSub: t('card.halalSub'),
      advice: it.date_end ? t('card.validUntil', { d: it.date_end }) : undefined };
  }
  if (it.status === 'expired') {
    return { ...base, tone: 'expired', icon: 'alert', bannerTitle: t('card.expired'), bannerSub: t('card.expiredSub', { d: it.date_end }), advice: t('card.expiredAdvice') };
  }
  if (it.status === 'revoked') {
    return { ...base, tone: 'haram', icon: 'ban', bannerTitle: t('card.revoked'), bannerSub: t('card.revokedSub'),
      buttons: [{ label: t('card.revokedBtn'), primary: true }] };
  }
  return { ...base, tone: 'unknown', icon: 'alert', bannerTitle: t('card.unknown'), bannerSub: t('card.unknownSub'), advice: t('card.unknownAdvice') };
}
