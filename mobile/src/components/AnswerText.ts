import { ApiItem } from '../api/client';
import { getLang } from '../i18n';

// 2-кезеңдегі қарапайым мәтіндік жауап. Толық карточка (статус түстері, мерзім) — 3-кезең.
export function answerText(items: ApiItem[]): string {
  const kk = getLang() === 'kk';
  const it = items[0];
  if (it.kind === 'company') {
    const until = it.date_end ? (kk ? ` Сертификат ${it.date_end} дейін жарамды.` : ` Сертификат действует до ${it.date_end}.`) : '';
    const st = it.status === 'active'
      ? (kk ? 'ҚМДБ базасында тіркелген.' : 'зарегистрирован в базе ДУМК.')
      : it.status === 'expired' ? (kk ? 'сертификатының мерзімі аяқталған.' : 'срок сертификата истёк.')
      : it.status === 'revoked' ? (kk ? 'сертификаты қайтарып алынған.' : 'сертификат отозван.')
      : (kk ? 'мәртебесі белгісіз.' : 'статус неизвестен.');
    return `«${it.title}» ${st}${it.status === 'active' ? until : ''}`;
  }
  const st = it.status === 'halal' ? (kk ? 'рұқсат етілген' : 'разрешена') : it.status === 'haram' ? (kk ? 'харам' : 'харам') : (kk ? 'күмәнді' : 'сомнительна');
  return `${it.title}${it.name ? ` (${it.name})` : ''}: ${st}.`;
}
