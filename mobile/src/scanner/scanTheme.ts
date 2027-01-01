import { colors, type ColorScheme } from '../theme/tokens';

// Сканер түстері: tokens.ts («Halal Sage & Emerald») және STATUS палитрасынан тікелей алынады.
export type ScanTone = 'halal' | 'soon' | 'expired' | 'haram' | 'missing' | 'searching';

const L = colors.light;
const D = colors.dark;

export const scanColors = {
  light: {
    camBg: '#b6bfb9', shelf: '#a0aba4',
    phBarBg: L.bgSurface2, phBarline: L.textTertiary, qrBg: L.bgSurface, qrLine: L.textSecondary,
    floatBg: L.cardSurface, floatShadow: 'rgba(18, 24, 21, 0.14)',
    cardBg: L.cardSurface, cardShadow: 'rgba(18, 24, 21, 0.12)', cardImg: L.photoEmpty, cardImgIcon: L.textTertiary,
    title: L.textPrimary, sub: L.textSecondary,
    logoBg: L.halalBg,
    marker: {
      halal: L.halalBg, soon: L.warnBg, expired: L.expiredBg,
      haram: L.haramBg, missing: L.unknownBg, searching: L.halalBg,
    } as Record<ScanTone, string>,
    markerText: L.textPrimary,
    badgeText: {
      halal: '#ffffff', soon: L.textPrimary, expired: '#ffffff',
      haram: '#ffffff', missing: '#ffffff', searching: L.textPrimary,
    } as Record<ScanTone, string>,
  },
  dark: {
    camBg: D.bgBase, shelf: D.bgSurface,
    phBarBg: D.borderStrong, phBarline: D.textSecondary, qrBg: D.bgSurface2, qrLine: D.textTertiary,
    floatBg: D.cardSurface, floatShadow: 'rgba(0, 0, 0, 0.5)',
    cardBg: D.cardSurface, cardShadow: 'rgba(0, 0, 0, 0.5)', cardImg: D.photoEmpty, cardImgIcon: D.textTertiary,
    title: D.textPrimary, sub: D.textSecondary,
    logoBg: D.halalBg,
    marker: {
      halal: D.halalBg, soon: D.warnBg, expired: D.expiredBg,
      haram: D.haramBg, missing: D.unknownBg, searching: D.halalBg,
    } as Record<ScanTone, string>,
    markerText: D.textPrimary,
    badgeText: {
      halal: '#ffffff', soon: L.textPrimary, expired: '#ffffff',
      haram: '#ffffff', missing: '#ffffff', searching: L.textPrimary,
    } as Record<ScanTone, string>,
  },
} as const;

export const scanTone: Record<ScanTone, string> = {
  halal: L.halalIcon, soon: L.warnIcon, expired: L.expiredIcon,
  haram: L.haramSolid, missing: L.textSecondary, searching: '#ffffff',
};
// Белгі мәтінінің түсі: сары мен «іздеп жатыр» — қара, қалғаны — ақ.
export const labelText: Record<ScanTone, string> = {
  halal: '#ffffff', soon: L.textPrimary, expired: '#ffffff',
  haram: '#ffffff', missing: '#ffffff', searching: L.textPrimary,
};
export const labelBg: Record<ScanTone, string> = { ...scanTone };

export const ph = {
  light: ['#899b94', '#7ca68f', '#a69282', '#9e8497'],
  dark: ['#35443e', '#2f4739', '#473e36', '#453642'],
} as const;
export type Scheme = ColorScheme;
