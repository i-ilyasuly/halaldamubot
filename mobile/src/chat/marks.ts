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
const DATE = /^(\d{1,2}\.\d{2}\.\d{4}|до \d)/;

/** Смайлик пен одан кейінгі мәтін -> мәртебесі. */
export function kindAfter(sign: string, rest: string): StatusKind {
  const hit = WORDS.find(([, re]) => re.test(rest))?.[0];
  if (hit) return hit;
  if (sign === '✅') return DATE.test(rest) ? 'active' : 'allowed';
  return sign === '❌' ? 'haram' : 'doubt';
}

/** Ұяшықта тек мәртебе тұрса («✅ Белсенді»), ол толық белгі болып салынады. */
export function wholeStatus(text: string): { kind: StatusKind; text: string } | null {
  const s = text.trim();
  const m = MARK.exec(s);
  const word = m?.index === 0 ? s.slice(m[0].length) : s;
  const hit = WORDS.map(([kind, re]) => ({ kind, len: re.exec(word)?.[0].length ?? 0 })).find((x) => x.len > 0);
  if (!hit || hit.len !== word.replace(/[.!]$/, '').length) return null;
  // Бір мәртебе барлық жерде бір сөзбен аталады.
  const say = /^мерзімі/i.test(word) ? 'Мерзімі өткен' : /^күдікті/i.test(word) ? 'Күмәнді' : word.replace(/[.!]$/, '');
  return { kind: hit.kind, text: say[0].toUpperCase() + say.slice(1) };
}

/** Белгінің қарпі мен таңбасы. Таңба смайликтің өзі: мәтін белгіленіп көшірілгенде мағынасы жоғалмайды. */
/** «Дереккөз:» сөзінің орнындағы телескоп (Патша, 2026-12-29): MarksCert қарпінде 🔭 орнында Iconsax иконкасы тұрады. */
export const SOURCE_MARK = '🔭';
export const MARK_CHAR: Record<StatusKind, readonly [font: 'MarksCert' | 'MarksFood', char: string]> = {
  active: ['MarksCert', '✅'], expired: ['MarksCert', '⚠'], soon: ['MarksCert', '⚠'], stopped: ['MarksCert', '❌'],
  allowed: ['MarksFood', '✅'], doubt: ['MarksFood', '⚠'], none: ['MarksFood', '⚠'], haram: ['MarksFood', '❌'],
};
