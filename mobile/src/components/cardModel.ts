import { ApiItem } from '../api/client';
import { CardModel } from './AnswerCard';
import { t } from '../i18n';
import type { ShareData } from '../share/shareStore';
import { getLang } from '../i18n';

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
function shareOf(it: Extract<ApiItem, { kind: 'company' }>, tone: 'halal' | 'warn' | 'expired', sub: string, now: Date): ShareData {
  const lines: ShareData['lines'] = [];
  if (it.date_end) lines.push({ label: t('share.valid'), value: tone === 'expired' ? it.date_end : t('card.untilShort', { d: it.date_end }) });
  if (it.region) lines.push({ label: t('share.maker'), value: it.region });
  const d = (n: number) => String(n).padStart(2, '0');
  return { tone, title: it.title, sub, lines, date: `${d(now.getDate())}.${d(now.getMonth() + 1)}.${now.getFullYear()}` };
}

export function toCardModel(it: ApiItem, now: Date = new Date()): CardModel {
  const m = toCardModelBase(it, now);
  if (it.kind === 'company' && (m.tone === 'halal' || m.tone === 'warn' || m.tone === 'expired')) {
    m.share = shareOf(it, m.tone, m.subtitle, now);
    if (it.address) {
      m.place = { id: it.id, title: it.title, subtitle: '', cert: '', tone: m.tone, badge: '', address: it.address, lat: it.lat ?? undefined, lon: it.lon ?? undefined };
      m.buttons = [{ label: t('place.route'), primary: false }];
    }
  }
  return m;
}

// Базадағы шарты («құрғақ күйінде халал, сұйық күйінде күмәнді»). Басқа тілде жазылса, жалпы түсіндірме беріледі.
function condition(info: string): string | null {
  const s = info.replace(/^[\s\-–•]+/, '').replace(/\s+/g, ' ').trim();
  if (s.length < 12 || s.length > 170 || /[әғқңөұүһі]/i.test(s) !== (getLang() !== 'ru')) return null;
  return s;
}

function toCardModelBase(it: ApiItem, now: Date): CardModel {
  if (it.kind === 'additive') {
    const code = it.title;
    const base = { title: it.title, subtitle: `${t('card.additive')}${it.name ? ` · ${it.name}` : ''}` };
    if (it.status === 'haram') {
      return { ...base, tone: 'haram', icon: 'ban', bannerTitle: t('card.haramAdd'), bannerSub: t('card.haramAddSub', { c: code }),
        rows: [{ code, label: it.info || it.name, tone: 'haram' }] };
    }
    if (it.status === 'doubtful') {
      return { ...base, tone: 'doubt', icon: 'flask', bannerTitle: t('card.doubt'), bannerSub: condition(it.info) ?? t('card.doubtSub'),
        advice: t('card.doubtAdvice') };
    }
    return { ...base, tone: 'halal', icon: 'ok', bannerTitle: t('card.halal'), bannerSub: it.info || t('card.halalSub') };
  }
  const place = it.address || it.region;
  const base = { title: it.title, subtitle: place ? place.replace(/\s*[\r\n]+\s*/g, ' ').replace(/^(ҚР|РК|КР)\s*,\s*/i, '').slice(0, 140) : t('card.company') };
  if (it.status === 'active') {
    const n = daysLeft(it.date_end, now);
    if (n !== null && n <= 30) {
      return { ...base, tone: 'warn', icon: 'clock', bannerTitle: t('card.soon', { n: Math.max(n, 0) }), bannerSub: t('card.soonSub', { d: it.date_end }),
        advice: t('card.soonAdvice') };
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
