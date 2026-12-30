import { advance } from '../thinking/metrics';

// Картадағы атауы жазылған белгілер: қайсысының атауы сыяды, қайсысы иконка күйінде қалады (Патша, 2026-12-28).
// Есеп бүкіл картаға бір-ақ рет, үлкейту деңгейіне қарап жасалады: картаны жылжытқанда атаулар орнынан секірмейді.

/** Белгінің өлшемі, dp. at — иконка ортасының шеткі қырынан қашықтығы: дәл осы нүкте мекеменің орнында тұрады. */
export const TAG = { h: 24, at: 12, icon: 16, gap: 3, end: 9, font: 12 } as const;
export const TAG_ON = { h: 32, at: 16, icon: 21, gap: 4, end: 13, font: 14 } as const;
const MAX_TEXT = 118;
const DOT = 6;      // көрші иконканың жабылмауы керек жүрегі (жарты ені)
const STACK = 13;   // бұдан жақын иконкалар онсыз да бірінің үстінде тұр: бір ғимарат
const APART = 3;    // екі белгінің арасы

/** «Hani» Karaganda → Hani: белгіге мекеменің негізгі аты ғана жазылады. */
export function shortName(title: string): string {
  const quoted = /[«"“‘]\s*([^«»"“”’]+?)\s*[»"”’]/.exec(title);
  return (quoted?.[1] ?? title.split(',')[0]).replace(/\s+/g, ' ').trim();
}

// Кесте 500 салмақтың ені, белгідегі жазу 600: сәл кеңірек.
const wide = (s: string, font: number) => { let em = 0; for (const ch of s) em += advance(ch); return em * font * 1.035; };

const known = new Map<string, { text: string; w: number }>();
/** Белгіге сыятын жазу және белгінің толық ені. */
export function tagOf(title: string, on = false): { text: string; w: number } {
  const key = on ? `+${title}` : title, was = known.get(key);
  if (was) return was;
  const size = on ? TAG_ON : TAG, room = on ? MAX_TEXT * 1.5 : MAX_TEXT;
  let text = shortName(title);
  if (wide(text, size.font) > room) {
    while (text.length > 1 && wide(`${text}…`, size.font) > room) text = text.slice(0, -1);
    text = `${text.trim()}…`;
  }
  const tag = { text, w: Math.ceil(size.at + size.icon / 2 + size.gap + wide(text, size.font) + 2 + size.end) };
  known.set(key, tag);
  return tag;
}

export type View = { lat: number; lon: number; zoom: number; heading?: number };
/** Жер нүктесі → экрандағы орны (карта ортасынан, dp). */
export function project(v: View): (p: { lat: number; lon: number }) => { x: number; y: number } {
  const size = 256 * 2 ** v.zoom, rad = Math.PI / 180;
  const flat = (lat: number, lon: number) => ({ x: ((lon + 180) / 360) * size, y: ((1 - Math.log(Math.tan(lat * rad) + 1 / Math.cos(lat * rad)) / Math.PI) / 2) * size });
  const mid = flat(v.lat, v.lon), a = -(v.heading ?? 0) * rad, cos = Math.cos(a), sin = Math.sin(a);
  return (p) => { const q = flat(p.lat, p.lon), dx = q.x - mid.x, dy = q.y - mid.y; return { x: dx * cos - dy * sin, y: dx * sin + dy * cos }; };
}

type Box = [left: number, top: number, right: number, bottom: number];
const hit = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/** Тор: жүздеген белгіні бірін-бірімен емес, тек көршілерімен салыстырады. */
class Grid {
  private cells = new Map<string, Box[]>();
  private each(b: Box, f: (key: string) => boolean | void) {
    for (let i = Math.floor(b[0] / 80); i <= Math.floor(b[2] / 80); i++) for (let j = Math.floor(b[1] / 80); j <= Math.floor(b[3] / 80); j++) if (f(`${i},${j}`)) return true;
    return false;
  }
  add(b: Box) { this.each(b, (k) => { const at = this.cells.get(k); if (at) at.push(b); else this.cells.set(k, [b]); }); }
  busy(b: Box, near?: Spot) {
    return this.each(b, (k) => !!this.cells.get(k)?.some((o) => hit(o, b) && !(near && Math.hypot((o[0] + o[2]) / 2 - near.x, (o[1] + o[3]) / 2 - near.y) < STACK)));
  }
}

export type TagSide = 'right' | 'left';
export type Spot = { id: string; x: number; y: number; w: number }; // w — атауымен белгінің ені; 0 — атауы жазылмайды
const SIDES: readonly TagSide[] = ['right', 'left'];
/**
 * Атаулар бірін-бірі және көрші жарамды мекеменің иконкасын жаппайды; алдымен оң жаққа, сыймаса сол жаққа қойылады.
 * spots — маңыздысынан бастап (белсенді → көрініс ортасына жақын). keep — бос қалуы тиіс жерлер. edge — шағын картаның шеті.
 */
export function layTags(spots: Spot[], keep: Box[] = [], edge?: Box): Map<string, TagSide> {
  const icons = new Grid(), taken = new Grid(), out = new Map<string, TagSide>();
  keep.forEach((b) => taken.add(b));
  spots.forEach((s) => { if (s.w) icons.add([s.x - DOT, s.y - DOT, s.x + DOT, s.y + DOT]); });
  spots.forEach((s) => {
    if (!s.w) return;
    for (const side of SIDES) {
      const box = boxOf(s, TAG, side);
      if (edge && (box[0] < edge[0] || box[2] > edge[2])) continue;
      // Белгінің иконкасы тұрған шеті онсыз да орнында: көршіні жауып қалмауы тек жазуынан талап етіледі.
      const textBox: Box = side === 'right' ? [s.x + TAG.icon / 2, box[1], box[2], box[3]] : [box[0], box[1], s.x - TAG.icon / 2, box[3]];
      if (taken.busy(box) || icons.busy(textBox, s)) continue;
      taken.add([box[0] - APART, box[1] - APART, box[2] + APART, box[3] + APART]);
      out.set(s.id, side);
      return;
    }
  });
  return out;
}

/** Иконкасы мекеменің дәл орнында, атауы оның оң не сол жағында тұрады. */
export function boxOf(s: Spot, size: { h: number; at: number } = TAG, side: TagSide = 'right'): Box {
  const left = side === 'left' ? s.x + size.at - s.w : s.x - size.at;
  return [left, s.y - size.h / 2, left + s.w, s.y + size.h / 2];
}
