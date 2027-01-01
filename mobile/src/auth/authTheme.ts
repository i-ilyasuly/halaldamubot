import { colors, type ColorScheme } from '../theme/tokens';

// Кіру экрандарының түстері: Halal Sage & Emerald бірыңғай жүйесі + Telegram бренд көгі.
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
    stageTop: '#ebf7ef',
    stageMid: L.bgSurface,
    halo: 'rgba(22, 121, 67, 0.10)',
    tgBg: L.waterBg,
    tgFg: L.waterFg,
    tgBorder: 'rgba(37, 119, 184, 0.28)',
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
    stageTop: '#102117',
    stageMid: D.bgSurface,
    halo: 'rgba(46, 168, 98, 0.14)',
    tgBg: D.waterBg,
    tgFg: D.waterFg,
    tgBorder: 'rgba(96, 165, 250, 0.28)',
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
