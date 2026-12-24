import { advance } from './metrics';

// Ойлану белгісінің өлшемі мен қозғалысы. Барлық сан Патша 2026-12-24 жіберген видеодан кадр-кадрымен өлшенген.
// Ұзындықтар қаріп өлшемінің үлесімен (em) берілген: видеода қаріп 128 px, қосымшада FONT.
export const FONT = 18;

export const EM = {
  padLeft: 100.2 / 128, padRight: 140.1 / 128, padY: 72 / 128, // қара пилюланың ішкі шеттері
  icon: 160 / 128, gap: 64.4 / 128, radius: 120 / 128,
  baseline: 125.5 / 128,        // белгінің үстінен жазу сызығына дейін
  letterSpacing: -0.02,
  bandHalf: 236 / 128,          // жарық сәулесінің жарты ені
  bandOverrun: 457 / 128,       // сәуле жазудың екі шетінен қанша шығады (барлығы)
  bandSpeed: (8.05 * 60) / 128, // em/с
  glowSigma: 20 / 128,          // жарықтың бұлдырлығы
  shadowY: 44 / 128, shadowBlur: 77 / 128,
} as const;

export const COLOR = {
  pill: '#000000', text: '#666666', light: '#ffffff',
  glow: 'rgba(255,132,29,0.9)', shadow: 'rgba(0,0,0,0.49)',
} as const;

export type IconKind = 'ring' | 'walk';
// Кадр парақтары (assets/thinking): 60 кадр/с. ring — ортадан жайылатын сақина, walk — ортаға жиналатын нүктелер.
export const SHEET = {
  ring: { frames: 80, cols: 10, rows: 8, start: 56 }, // 56-кадр: ортаңғы нүкте енді жана бастайды
  walk: { frames: 240, cols: 16, rows: 15, start: 0 },
} as const;
export const FPS = 60;

/** Берілген уақыттағы кадр нөмірі. */
export function sheetFrame(kind: IconKind, ms: number): number {
  'worklet';
  const s = SHEET[kind];
  // 0.001: 16.6667 мс сияқты бөлшек бір кадр артта қалмауы үшін.
  return (s.start + Math.floor((ms * FPS) / 1000 + 0.001)) % s.frames;
}

export type Glyph = { ch: string; x: number; w: number };
/** Әріптердің орны, em. */
export function layoutText(text: string): { glyphs: Glyph[]; width: number } {
  const glyphs: Glyph[] = [];
  let x = 0;
  for (const ch of text) {
    const w = advance(ch);
    glyphs.push({ ch, x, w });
    x += w + EM.letterSpacing;
  }
  return { glyphs, width: x };
}

/** Сәуле ортасы, жазу басынан em. Сәуле сол жақтан кіріп, оң жақтан шығып, қайта басталады. */
export function bandCenter(ms: number, textWidth: number): number {
  'worklet';
  const travel = textWidth + EM.bandOverrun;
  return ((ms / 1000) * EM.bandSpeed) % travel - EM.bandOverrun / 2;
}

/** Сәуленің берілген жердегі күші, 0…1 (ортасында 1, шетіне қарай түзу сызықпен азаяды). */
export function bandLevel(x: number, center: number): number {
  'worklet';
  return Math.max(0, 1 - Math.abs(x - center) / EM.bandHalf);
}

const pillWidth = (textWidth: number) => EM.padLeft + EM.icon + EM.gap + textWidth + EM.padRight;

/** Пилюланың барлық өлшемі, dp. round — экран пикселіне дейін дөңгелектеу (кадрлар бұлдырамауы үшін). */
export function pillLayout(label: string, fontScale: number, screen: number, round: (v: number) => number) {
  const text = layoutText(label);
  // Ұзын жазу тар экранға сыймаса, белгі тұтасымен кішірейеді.
  const em = Math.min(FONT * Math.min(fontScale, 1.3), (screen - 32) / pillWidth(text.width));
  const icon = round(EM.icon * em);
  const top = round(EM.padY * em);
  const baseline = top + EM.baseline * em;
  // Жарық жолағы әріптердің биіктігін ғана алады.
  const stripTop = round(baseline - em);
  const stripHeight = round(1.35 * em);
  return {
    glyphs: text.glyphs, textEm: text.width, em, icon, top, baseline, stripTop,
    left: round(EM.padLeft * em), gap: round(EM.gap * em), bleed: round(2),
    width: pillWidth(text.width) * em, height: icon + 2 * top, textWidth: round(text.width * em),
    stripHeight, bandWidth: 2 * EM.bandHalf * em,
  };
}
