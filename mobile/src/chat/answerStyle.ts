import type { TextStyle } from 'react-native';
import { advance } from '../thinking/metrics';
import { font } from '../theme/fonts';

// Жауаптың көрінісі. Барлық сан Патша 2026-12-26 жіберген Gemini скриншоттарынан өлшенген (1080 px = 360 dp).
export const LINE: TextStyle = { fontFamily: font.regular, fontSize: 16, lineHeight: 26 };
export const TABLE_LINE: TextStyle = { fontSize: 16, lineHeight: 22 };
export const HEAD: Record<string, TextStyle> = {
  h1: { fontFamily: font.semibold, fontSize: 24, lineHeight: 34, letterSpacing: -0.6 },
  h2: { fontFamily: font.semibold, fontSize: 20, lineHeight: 30, letterSpacing: -0.5 },
  h3: { fontFamily: font.medium, fontSize: 18, lineHeight: 27, letterSpacing: -0.35 },
  h4: { fontFamily: font.medium, fontSize: 16, lineHeight: 26 },
  h5: { fontFamily: font.medium, fontSize: 16, lineHeight: 26 },
  h6: { fontFamily: font.medium, fontSize: 14, lineHeight: 22 },
};

/** Тізім, dp: мәтіннің шегінісі, нөмірдің оң шеті мен мәтіннің арасы, нүкте, ішкі тізім. */
export const LIST = { indent: 16, number: 6, dot: 5, dotX: 6, dotY: 13.6, nested: 8, deeper: 40 } as const;
export const CELL = { x: 12, y: 8, radius: 12 } as const;

// Блоктың үстіндегі және астындағы бос орын, dp: көрші екеуінің арасы — біріншісінің асты мен екіншісінің үсті.
const AROUND: Record<string, readonly [number, number]> = {
  p: [0, 8], h1: [12, 16], h2: [12, 16], h3: [12, 20], h4: [12, 8], h5: [12, 8], h6: [12, 8],
  ul: [0, 16], ol: [0, 16], blockquote: [8, 16], table: [8, 24], pre: [8, 8], details: [8, 8], hr: [32, 32],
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

/**
 * Баған ендері, dp. Сыйса, кесте толық енге жайылады; сәл сыймаса, ең енді бағандар қысылады (сөз ортасынан бөлінбейді);
 * мүлде сыймаса, табиғи енінде қалып, сырғытылады.
 */
export function columnWidths(rows: string[][], box: number, fontScale: number): number[] {
  const cols = Math.max(1, ...rows.map((r) => r.length));
  const em = 16 * fontScale, pad = 2 * CELL.x + 2;
  const natural: number[] = [], least: number[] = [];
  for (let j = 0; j < cols; j++) {
    const cells = rows.map((r) => r[j] ?? '');
    natural.push(Math.ceil(Math.min(MAX_CELL * fontScale, Math.max(...cells.map((x) => Math.max(...x.split('\n').map((l) => textWidth(l, em))))))) + pad);
    least.push(Math.min(natural[j], Math.ceil(Math.max(...cells.flatMap((x) => x.split(/[ \n\t]+/)).map((w) => textWidth(w, em)))) + pad));
  }
  const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);
  const total = sum(natural);
  if (total <= box) return natural.map((w) => w + ((box - total) * w) / total);
  // Екі бағанды кесте әрқашан сыйдырылады; көп бағандыда қысылған баған тым тар болмауы керек.
  const floor = least.map((w, j) => Math.min(natural[j], cols > 2 ? Math.max(w, 104) : w));
  if (sum(floor) > box) return cols > 2 ? natural : [box * 0.4, box * 0.6];
  const w = [...natural];
  for (let over = total - box; over > 0.5;) {
    const open = w.map((x, j) => j).filter((j) => w[j] > floor[j] + 0.1);
    if (!open.length) break;
    const top = Math.max(...open.map((j) => w[j]));
    const widest = open.filter((j) => w[j] > top - 0.1);
    const next = Math.max(0, ...open.filter((j) => w[j] <= top - 0.1).map((j) => w[j]));
    const step = Math.min(over / widest.length, top - Math.max(next, ...widest.map((j) => floor[j])));
    const cut = step > 0 ? step : Math.min(over / widest.length, 1);
    for (const j of widest) { const d = Math.min(cut, w[j] - floor[j]); w[j] -= d; over -= d; }
  }
  return w;
}
