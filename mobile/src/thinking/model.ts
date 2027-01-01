import { advance } from './metrics';
import { colors } from '../theme/tokens';

// Ойлану белгісінің өлшемі мен қозғалысы. Барлық сан Патша 2026-12-24 жіберген видеодан кадр-кадрымен өлшенген.
// Ұзындықтар қаріп өлшемінің үлесімен (em) берілген: видеода қаріп 128 px, қосымшада FONT.
// Патша кейін (сол күні 08:46) жазуды кішірейтті: қаріп 18 → 14.
export const FONT = 14;

export const EM = {
  icon: 21 / 14, gap: 64.4 / 128, // иконка 21 dp: әр қадамның пішіні танылуы үшін (Патша, 2026-12-29)
  baseline: 21 / 28 + 0.329,    // белгінің үстінен жазу сызығына дейін: бас әріптің ортасы белгінің ортасында
  letterSpacing: 0,
  bandHalf: 236 / 128,          // жарық сәулесінің жарты ені
  bandOverrun: 457 / 128,       // сәуле жазудың екі шетінен қанша шығады (барлығы)
  bandSpeed: (8.05 * 60) / 128, // em/с
  glowSigma: 20 / 128,          // жарықтың бұлдырлығы
} as const;

// Сұр жазу сәуле астында көк, жасыл, сары болып жанады — tokens.ts («Halal Sage & Emerald») бірыңғай түстері.
// Қадам иконкаларының түстері де осы: StepIcon.tsx.
export const COLOR = {
  dark: { text: colors.dark.textTertiary, light: [colors.dark.blue, colors.dark.halalIcon, colors.dark.warnIcon], glow: 0.8 },
  light: { text: colors.light.textTertiary, light: [colors.light.blue, colors.light.halalIcon, colors.light.warnIcon], glow: 0.6 },
} as const;

const TURN = 2.3; // бір түстен келесісіне дейін, em: сәуленің ішінде қашан да екі-үш түс көрінеді
/** Жазудың бойымен түстер: көк, жасыл, сары, жасыл, көк, … k — нешінші аялдама, n — түс саны. */
const wave = (k: number, n: number) => { const i = k % (2 * n - 2); return i < n ? i : 2 * n - 2 - i; };
/** Түстердің аялдамалары. at — жазу басынан em, i — түстің нөмірі. */
export const hueStops = (n: number, width: number) => Array.from({ length: Math.ceil(width / TURN) + 1 }, (_, k) => ({ at: k * TURN, i: wave(k, n) }));
/** Әріптің жарығы қай түсте: ең жақын аялдама. */
export const hueAt = (n: number, x: number) => wave(Math.round(x / TURN), n);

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

/** Белгі мен жазудың барлық өлшемі, dp. round — экран пикселіне дейін дөңгелектеу (кадрлар бұлдырамауы үшін). */
export function measure(label: string, fontScale: number, screen: number, round: (v: number) => number) {
  const text = layoutText(label);
  const total = EM.icon + EM.gap + text.width;
  // Ұзын жазу тар экранға сыймаса, белгі тұтасымен кішірейеді.
  const em = Math.min(FONT * Math.min(fontScale, 1.3), (screen - 32) / total);
  const icon = round(EM.icon * em);
  // Чат жолының биіктігімен бірдей: белгі жауапқа ауысқанда бет секірмейді.
  const height = Math.max(round(24 * Math.min(fontScale, 1.3)), icon);
  const top = round((height - icon) / 2);
  const baseline = top + EM.baseline * em;
  return { ...shineLine(text, em, height, baseline, round), icon, top, gap: round(EM.gap * em), width: total * em };
}

/** Жарық жүгіретін бір жолдың өлшемі, dp. */
export function shineLine(text: { glyphs: Glyph[]; width: number }, em: number, height: number, baseline: number, round: (v: number) => number) {
  return {
    glyphs: text.glyphs, textEm: text.width, em, height, baseline, bleed: round(2),
    stripTop: round(baseline - em), // жарық жолағы әріптердің биіктігін ғана алады
    textWidth: round(text.width * em), stripHeight: round(1.35 * em), bandWidth: 2 * EM.bandHalf * em,
  };
}
export type Line = ReturnType<typeof shineLine>;
