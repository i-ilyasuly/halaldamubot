import { colors, hexAlpha, type ColorScheme } from '../theme/tokens';

// Кіру экрандарының түстері: барлығы palette.ts → tokens.ts жүйесінен алынады (+ Telegram бренд көгі).
const L = colors.light;
const D = colors.dark;

export const AUTH_THEME: Record<ColorScheme, {
  stageTop: string;
  stageMid: string;
  halo: string;
  tgBg: string;
  tgFg: string;
  tgBorder: string;
  segOn: string;
  segOff: string;
  greenBtn: string;
  greenBtnFg: string;
  greenSoft: string;
  greenFg: string;
  greenIcon: string;
  errSoft: string;
  errFg: string;
  blueAccent: string;
}> = {
  light: {
    stageTop: L.halalBg,
    stageMid: L.bgSurface,
    halo: hexAlpha(L.brandPrimary, 0.12),
    tgBg: L.waterBg,
    tgFg: L.waterFg,
    tgBorder: hexAlpha(L.blue, 0.30),
    segOn: L.brandPrimary,
    segOff: L.borderDefault,
    greenBtn: L.brandPrimary,
    greenBtnFg: L.textOnBrand,
    greenSoft: L.halalBg,
    greenFg: L.halalFg,
    greenIcon: L.halalIcon,
    errSoft: L.haramBg,
    errFg: L.haramFg,
    blueAccent: '#2aabee', // Telegram ресми бренд түсі
  },
  dark: {
    stageTop: D.halalBg,
    stageMid: D.bgSurface,
    halo: hexAlpha(D.brandPrimary, 0.14),
    tgBg: D.waterBg,
    tgFg: D.waterFg,
    tgBorder: hexAlpha(D.blue, 0.28),
    segOn: D.brandPrimary,
    segOff: D.borderDefault,
    greenBtn: D.brandPrimary,
    greenBtnFg: D.textOnBrand,
    greenSoft: D.halalBg,
    greenFg: D.halalFg,
    greenIcon: D.halalIcon,
    errSoft: D.haramBg,
    errFg: D.haramFg,
    blueAccent: '#5bc5f8', // Telegram бренд түсі (түнгі)
  },
};
