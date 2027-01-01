import type { TextStyle } from 'react-native';
import { advance } from '../thinking/metrics';
import { font } from '../theme/fonts';
import { type } from '../theme/type';

// Жауаптың көрінісі. Барлық сан Патша 2026-12-26 жіберген Gemini скриншоттарынан өлшенген (1080 px = 360 dp).
export const LINE: TextStyle = { fontFamily: font.regular, fontSize: 16, lineHeight: 26 };
export const SOURCE: TextStyle = { fontSize: 12, lineHeight: 17 }; // «Дереккөз: …»
export const TABLE_LINE: TextStyle = { fontSize: 16, lineHeight: 22 };
export const TABLE_TIGHT: TextStyle = { fontSize: 14, lineHeight: 20 };
export const HEAD: Record<string, TextStyle> = {
  h1: { fontFamily: font.semibold, fontSize: 24, lineHeight: 32, letterSpacing: -0.5 },
  h2: { fontFamily: font.semibold, fontSize: 21, lineHeight: 29, letterSpacing: -0.4 },
  h3: { fontFamily: font.semibold, fontSize: 19.5, lineHeight: 27, letterSpacing: -0.3 },
  h4: { fontFamily: font.semibold, fontSize: 17, lineHeight: 25, letterSpacing: -0.2 },
  h5: { fontFamily: font.semibold, fontSize: 16, lineHeight: 24 },
  h6: { fontFamily: font.medium, fontSize: 15, lineHeight: 22 },
};

export const CODE: TextStyle = { fontFamily: 'monospace', fontSize: 14, lineHeight: 21 };

/** Чаттағы мәтіннің баптаудан таңдалатын өлшемі, пайызбен. */
export const SIZES = { min: 85, max: 135, step: 5 } as const;
const grow = (s: TextStyle, z: number): TextStyle => (z === 1 ? s : { ...s, fontSize: Math.round((s.fontSize ?? 16) * z * 2) / 2, lineHeight: Math.round((s.lineHeight ?? 24) * z) });
const make = (z: number) => ({
  z, LINE: grow(LINE, z), SOURCE: grow(SOURCE, z), TABLE_LINE: grow(TABLE_LINE, z), TABLE_TIGHT: grow(TABLE_TIGHT, z), CODE: grow(CODE, z), BUBBLE: grow(type.chat, z),
  HEAD: Object.fromEntries(Object.entries(HEAD).map(([k, s]) => [k, grow(s, z)])) as Record<string, TextStyle>,
});
const made = new Map<number, ReturnType<typeof make>>();
/** Чат мәтінінің барлық стилі берілген өлшемде. Бірдей өлшемге бірдей нысан қайтады: қайта салу артық болмайды. */
export function sizesAt(percent: number) {
  let s = made.get(percent);
  if (!s) made.set(percent, (s = make(percent / 100)));
  return s;
}

/** Тізім, dp: нүктелі/нөмірлі шегіністер, нөмір-мәтін арасы, нүкте, ішкі тізім сатысы, тармақ арасы. */
export const LIST = {
  indent: 22,
  olIndent: 26,
  number: 8,
  dot: 5.5,
  dotX: 9,
  dotY: 13.2,
  nested: 10,
  deeper: 26,
  itemGap: 10,
} as const;
export const CELL = { x: 12, y: 9, radius: 14, tightX: 9 } as const;

// Блоктың үстіндегі және астындағы бос орын, dp: көрші екеуінің арасы — біріншісінің асты мен екіншісінің үсті.
// Тақырып өз бөліміне жақын (асты тар), алдыңғы бөлімнен алшақ (үсті кең) тұрады.
const AROUND: Record<string, readonly [number, number]> = {
  p: [0, 12], h1: [24, 10], h2: [22, 10], h3: [20, 8], h4: [16, 6], h5: [12, 4], h6: [12, 4],
  ul: [6, 14], ol: [6, 14], blockquote: [12, 14], table: [12, 18], pre: [12, 14], details: [12, 14], hr: [16, 16], cards: [8, 14],
};
type Block = { tag: string; children: unknown[] };
const endsNested = (n: Block) => {
  const last = n.children.filter((k) => typeof k === 'object').pop() as Block | undefined;
  return !!last?.children.some((k) => typeof k === 'object' && ['ul', 'ol'].includes((k as Block).tag));
};
export const gapBetween = (a: Block, b: Block): number =>
  (AROUND[a.tag] ?? AROUND.p)[1] + ((a.tag === 'ul' || a.tag === 'ol') && endsNested(a) ? LIST.nested : 0) + (AROUND[b.tag] ?? AROUND.p)[0];

const MAX_CELL = 200; // мәтін бұдан ұзын болса, келесі жолға көшеді
const textWidth = (s: string, em: number) => { let w = 0; for (const ch of s) w += ch.length > 1 ? 1.3 : advance(ch); return w * em; };

/** Мәртебе белгісінің ені, dp (Status.tsx: иконкасы 15, арасы 4, шеттері 14). Қосымша мерзімі болса, соның да ені ескеріледі. */
export const statusWidth = (label: string, fontScale: number, sub?: string) => {
  const pill = Math.ceil(textWidth(label, 12 * fontScale) * 1.08) + 35;
  if (!sub) return pill;
  return Math.max(pill, Math.ceil(textWidth(sub, 12 * fontScale) * 1.02) + 4);
};

export type Grid = { widths: number[]; tight: boolean };
/**
 * Баған ендері, dp. Сыйса, кесте толық енге жайылады; сыймаса, ең енді бағандар қысылады (сөз ортасынан бөлінбейді);
 * сонда да сыймаса, жазуы кішірек ықшам түрі алынады: салыстыруда екінші нәрсе экраннан тыс қалып қоймауы керек
 * (Патша, 2026-12-26). Мүлде сыймаса ғана табиғи енінде қалып, сырғытылады.
 * Ұяшық — мәтін не ені белгілі мәртебе белгісі (сан, dp): белгі қысылмайды.
 */
export function gridOf(rows: (string | number)[][], box: number, fontScale: number): Grid {
  const cols = Math.max(1, ...rows.map((r) => r.length));
  const measure = (size: number, x: number) => {
    const em = size * fontScale, pad = 2 * x + 2;
    const natural: number[] = [], least: number[] = [];
    for (let j = 0; j < cols; j++) {
      const cells = rows.map((r) => r[j] ?? '');
      const texts = cells.filter((x): x is string => typeof x === 'string'), fixed = Math.max(0, ...cells.filter((x): x is number => typeof x === 'number'));
      natural.push(Math.ceil(Math.max(fixed, Math.min(MAX_CELL * fontScale, Math.max(0, ...texts.flatMap((x) => x.split('\n').map((l) => textWidth(l, em))))))) + pad);
      least.push(Math.min(natural[j], Math.ceil(Math.max(fixed, ...texts.flatMap((x) => x.split(/[ \n\t]+/)).map((w) => textWidth(w, em)))) + pad));
    }
    return { natural, least };
  };
  const normal = measure(16, CELL.x);
  const fit = squeeze(normal.natural, normal.least, box);
  if (fit) return { widths: fit, tight: false };
  const small = measure(14, CELL.tightX);
  const tight = squeeze(small.natural, small.least, box);
  if (tight) return { widths: tight, tight: true };
  return { widths: cols > 2 ? normal.natural : [box * 0.4, box * 0.6], tight: false };
}

const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);
/** Бағандарды экран еніне келтіреді; сөздер бөлінбей сыймаса, null. */
function squeeze(natural: number[], least: number[], box: number): number[] | null {
  const total = sum(natural);
  if (total <= box) return natural.map((w) => w + ((box - total) * w) / total);
  if (sum(least) > box) return null;
  const w = [...natural];
  for (let over = total - box; over > 0.5;) {
    const open = w.map((_, j) => j).filter((j) => w[j] > least[j] + 0.1);
    if (!open.length) break;
    const top = Math.max(...open.map((j) => w[j]));
    const widest = open.filter((j) => w[j] > top - 0.1);
    const next = Math.max(0, ...open.filter((j) => w[j] <= top - 0.1).map((j) => w[j]));
    const step = Math.min(over / widest.length, top - Math.max(next, ...widest.map((j) => least[j])));
    const cut = step > 0 ? step : Math.min(over / widest.length, 1);
    for (const j of widest) { const d = Math.min(cut, w[j] - least[j]); w[j] -= d; over -= d; }
  }
  return w;
}
