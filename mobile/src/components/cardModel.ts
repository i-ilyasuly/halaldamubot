import { ApiItem } from '../api/client';
import { CardModel } from './AnswerCard';
import { getLang, t } from '../i18n';
import { cleanBrandTitle } from '../places/detail/model';
import type { ShareData } from '../share/shareStore';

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
function shareOf(it: Extract<ApiItem, { kind: 'company' }>, tone: 'halal' | 'warn' | 'expired' | 'revoked', sub: string, now: Date): ShareData {
  const lines: ShareData['lines'] = [];
  if (it.date_end) lines.push({ label: t('share.valid'), value: tone === 'expired' || tone === 'revoked' ? it.date_end : t('card.untilShort', { d: it.date_end }) });
  if (it.region) lines.push({ label: t('share.maker'), value: it.region });
  const d = (n: number) => String(n).padStart(2, '0');
  const title = cleanBrandTitle(it.title) || it.title;
  return { tone, title, sub, lines, date: `${d(now.getDate())}.${d(now.getMonth() + 1)}.${now.getFullYear()}` };
}

export function toCardModel(it: ApiItem, now: Date = new Date()): CardModel {
  const m = toCardModelBase(it, now);
  if (it.kind === 'company' && (m.tone === 'halal' || m.tone === 'warn' || m.tone === 'expired')) {
    const title = cleanBrandTitle(it.title) || it.title;
    m.share = shareOf(it, m.tone, m.subtitle, now);
    if (it.address) {
      m.place = { id: it.id, title, subtitle: '', cert: '', tone: m.tone, badge: '', address: it.address, lat: it.lat ?? undefined, lon: it.lon ?? undefined };
      m.buttons = [{ label: t('place.route'), primary: false }];
    }
  } else if (it.kind === 'company' && it.status === 'revoked') {
    m.share = shareOf(it, 'revoked', m.subtitle, now);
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
      return { ...base, tone: 'haram', kind: 'haram', bannerTitle: t('card.haramAdd'), bannerSub: t('card.haramAddSub', { c: code }),
        rows: [{ code, label: it.info || it.name, tone: 'haram' }] };
    }
    if (it.status === 'doubtful') {
      return { ...base, tone: 'doubt', kind: 'doubt', bannerTitle: t('card.doubt'), bannerSub: condition(it.info) ?? t('card.doubtSub'),
        advice: t('card.doubtAdvice') };
    }
    return { ...base, tone: 'halal', kind: 'allowed', bannerTitle: t('card.halal'), bannerSub: it.info || t('card.halalSub') };
  }
  const place = it.address || it.region;
  const title = cleanBrandTitle(it.title) || it.title;
  const base = { title, subtitle: place ? place.replace(/\s*[\r\n]+\s*/g, ' ').replace(/^(ҚР|РК|КР)\s*,\s*/i, '').slice(0, 140) : t('card.company') };
  const n = daysLeft(it.date_end, now);
  const over = it.status === 'active' && n !== null && n < 0; // офлайн база ескіріп, мерзімі сол арада бітіп қалған
  if (it.status === 'active' && !over) {
    if (n !== null && n <= 30) {
      return { ...base, tone: 'warn', kind: 'soon', bannerTitle: t('card.soon', { n }), bannerSub: t('card.soonSub', { d: it.date_end, n }) };
    }
    return { ...base, tone: 'halal', kind: 'active', bannerTitle: t('card.halal'), bannerSub: it.date_end ? t('card.validUntil', { d: it.date_end }) : t('card.halalSub') };
  }
  if (it.status === 'expired' || over) {
    return { ...base, tone: 'expired', kind: 'expired', bannerTitle: t('card.expired'), bannerSub: t('card.expiredSub', { d: it.date_end }), advice: t('card.expiredAdvice') };
  }
  if (it.status === 'revoked') {
    return { ...base, tone: 'haram', kind: 'stopped', bannerTitle: t('card.revoked'), bannerSub: t('card.revokedSub'),
      buttons: [{ label: t('card.revokedBtn'), primary: true }] };
  }
  return { ...base, tone: 'unknown', kind: 'none', bannerTitle: t('card.unknown'), bannerSub: t('card.unknownSub'), advice: t('card.unknownAdvice') };
}
