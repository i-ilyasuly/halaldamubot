import type { StatusKind } from '../theme/glyphs';

// Сервер мәртебені смайликпен жазады (✅ ⚠️ ❌): қосымша оның орнына сайттағы белгіні салады (Патша, 2026-12-28).
// Қай белгі екенін смайликтен кейінгі сөз айтады: «✅ белсенді» — сертификат, «✅ рұқсат» — қоспа.
export const MARK = /(✅|❌|⚠)\uFE0F?[ \u00a0]*/u;
const WORDS: [StatusKind, RegExp][] = [
  ['active', /^(белсенді|жарамды|активен|действу|действителен)/i],
  ['expired', /^(мерзімі (өткен|аяқталған|біткен)|просрочен|срок (действия )?(истёк|истек)|истёк|истек)/i],
  ['stopped', /^(тоқтатылған|қайтарып алынған|остановлен|отозван)/i],
  ['allowed', /^(рұқсат( етілген)?|халал|адал|разрешен[оаы]?|халяль)/i],
  ['doubt', /^(күдікті|күмәнді|сомнительн(о|ая|ый|ые))/i],
  ['haram', /^(харам|тыйым салынған|запрещен[оаы]?)/i],
];
const DATE = /^(\d{1,2}\.\d{2}\.\d{4}|до \d)/i;

/** Смайлик пен одан кейінгі мәтін -> мәртебесі. */
export function kindAfter(sign: string, rest: string): StatusKind {
  const hit = WORDS.find(([, re]) => re.test(rest))?.[0];
  if (hit) return hit;
  if (sign === '✅') return DATE.test(rest) ? 'active' : 'allowed';
  return sign === '❌' ? 'haram' : 'doubt';
}

/** Смайликтен кейін бірден мәртебе сөзі тұрса («✅ Рұқсат етілген»), оның ұзындығын қайтарады (мәтін ішінде түсті ерекшелеу үшін). */
export function statusLead(rest: string): { kind: StatusKind; len: number } | null {
  for (const [kind, re] of WORDS) {
    const m = re.exec(rest);
    if (m && m[0].length > 0) {
      const next = rest[m[0].length] ?? '';
      if (!next || /[\s.,;:!?()—–-]/.test(next)) return { kind, len: m[0].length };
    }
  }
  return null;
}

/** Ұяшықта мәртебе тұрса («✅ Белсенді», «✅ 24.08.2027 дейін», «⚠️ Күмәнді (тегіне қарай)»), толық белгіге айналады. */
export function wholeStatus(text: string): { kind: StatusKind; text: string; sub?: string } | null {
  const s = text.trim();
  const m = MARK.exec(s);
  const hasMark = m?.index === 0;
  const word = hasMark ? s.slice(m[0].length).trim() : s;
  if (!word) return null;

  // 1) «✅ 24.08.2027 дейін» / «✅ до 24.08.2027» — мәртебе белгісі + мерзімі
  if (hasMark && m[1] === '✅' && DATE.test(word) && word.length <= 28) {
    const isRu = /^до\s/i.test(word);
    return { kind: 'active', text: isRu ? 'Активен' : 'Белсенді', sub: word.replace(/[.!]$/, '') };
  }

  const hit = WORDS.map(([kind, re]) => ({ kind, len: re.exec(word)?.[0].length ?? 0 })).find((x) => x.len > 0);
  if (!hit) return null;

  const base = word.slice(0, hit.len);
  const rest = word.slice(hit.len).replace(/[.!]$/, '').trim();
  let sub: string | undefined;
  if (rest) {
    // Тек қысқа жақшадағы түсініктеме немесе мерзім болса ғана (ұзын сөйлемді pill-ге айналдырмаймыз)
    const stripped = rest.replace(/^\(([^()]+)\)$/, '$1').replace(/^[,·—–-]\s*/, '').trim();
    if (!stripped || stripped.length > 28) return null;
    if (!hasMark && !DATE.test(stripped) && !/\d{4}/.test(stripped)) return null;
    sub = stripped;
  }

  // Бір мәртебе барлық жерде бір сөзбен аталады.
  const say = /^мерзімі/i.test(base) ? 'Мерзімі өткен' : /^күдікті/i.test(base) ? 'Күмәнді' : base;
  return { kind: hit.kind, text: say[0].toUpperCase() + say.slice(1), sub };
}

/** Белгінің қарпі мен таңбасы. Таңба смайликтің өзі: мәтін белгіленіп көшірілгенде мағынасы жоғалмайды. */
/** «Дереккөз:» сөзінің орнындағы телескоп (Патша, 2026-12-29): MarksCert қарпінде 🔭 орнында Iconsax иконкасы тұрады. */
export const SOURCE_MARK = '🔭';
export const MARK_CHAR: Record<StatusKind, readonly [font: 'MarksCert' | 'MarksFood', char: string]> = {
  active: ['MarksCert', '✅'], expired: ['MarksCert', '⚠'], soon: ['MarksCert', '⚠'], stopped: ['MarksCert', '❌'],
  allowed: ['MarksFood', '✅'], doubt: ['MarksFood', '⚠'], none: ['MarksFood', '⚠'], haram: ['MarksFood', '❌'],
};
