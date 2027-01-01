// Halal Damu бірыңғай түстер жүйесі — барлық негізгі түстер palette.ts файлынан алынады.
import {
  ACCENT_PALETTES,
  DEFAULT_ACCENT,
  hexAlpha,
  PALETTE,
  type AccentId,
  type ColorScheme,
} from './palette';

export type { AccentId, ColorScheme };
export { PALETTE, hexAlpha };

export type Colors = {
  // 1. Беттер мен шекаралар (акценттің 2–3 % жұмсақ реңкімен)
  bgBase: string;
  bgSurface: string;
  bgSurface2: string;
  bgOverlay: string;
  cardSurface: string;
  photoEmpty: string;
  heroEmpty: string;
  scrim: string;
  scrimStrong: string;
  textPrimary: string;
  textSecondary: string;
  textTertiary: string;
  textOnBrand: string;
  borderDefault: string;
  borderStrong: string;

  // 2. Пайдаланушы таңдаған акцент және негізгі батырмалар
  brandPrimary: string;
  brandPrimaryDark: string;
  brandSoft: string;
  brandSoftFg: string;
  brandAccent: string;
  brandLink: string;
  tonalBg: string;
  tonalFg: string;
  routeSolid: string;
  routeSolidFg: string;
  scannerFrame: string;

  // 3. Чат және интерактив
  bubbleUser: string;
  bubbleHeld: string;
  blue: string;
  textOnBlue: string;
  select: string;

  // 4. ҚМДБ halaldamu.kz ресми мәртебе палитрасы (акцентке тәуелсіз, ӨЗГЕРМЕЙДІ)
  halalBg: string;
  halalFg: string;
  halalIcon: string;
  warnBg: string;
  warnFg: string;
  warnIcon: string;
  expiredBg: string;
  expiredFg: string;
  expiredIcon: string;
  haramBg: string;
  haramFg: string;
  haramIcon: string;
  haramSolid: string;
  haramSolidFg: string;
  doubtBg: string;
  doubtFg: string;
  unknownBg: string;
  unknownFg: string;
  waterBg: string;
  waterFg: string;
  waterIcon: string;

  // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
  answerLine: string;
  answerHead: string;
  answerHeadLine: string;
  codeText: string;
  link: string;
  feedbackNegative: string;
  quoteHalalBar: string;
  quoteWarnBar: string;
  quoteHaramBar: string;
  quoteNeutralBar: string;

  // 6. Навигация және жолақтар
  tabActiveBg: string;
  tabIcon: string;
  tabIconActive: string;
  iconMenu: string;
  iconPlus: string;
  iconMic: string;
  iconSend: string;
  homeIndicator: string;
};

function buildColors(scheme: ColorScheme, accent: AccentId): Colors {
  const A = ACCENT_PALETTES[accent][scheme];
  if (scheme === 'light') {
    const L = PALETTE.light;
    return {
      // 1. Беттер мен шекаралар
      bgBase: A.bgBase, bgSurface: A.bgSurface, bgSurface2: A.bgSurface2, bgOverlay: A.bgOverlay,
      cardSurface: A.bgBase, photoEmpty: A.bgSurface2, heroEmpty: A.bgSurface2,
      scrim: hexAlpha(A.bgOverlay, 0.45), scrimStrong: hexAlpha(A.bgOverlay, 0.58),
      textPrimary: A.textPrimary, textSecondary: A.textSecondary, textTertiary: A.textTertiary, textOnBrand: A.onBrand,
      borderDefault: A.borderDefault, borderStrong: A.borderStrong,

      // 2. Акцент және негізгі батырмалар
      brandPrimary: A.main, brandPrimaryDark: A.dark, brandSoft: A.soft, brandSoftFg: A.softFg,
      brandAccent: L.yellow, brandLink: A.brandLink,
      tonalBg: A.main, tonalFg: A.onBrand,
      routeSolid: A.routeSolid, routeSolidFg: A.routeSolidFg,
      scannerFrame: A.scannerFrame,

      // 3. Чат және интерактив
      bubbleUser: A.soft, bubbleHeld: A.held,
      blue: L.blue, textOnBlue: L.textOnBrand,
      select: A.held,

      // 4. ҚМДБ halaldamu.kz ресми мәртебе палитрасы (өзгермейді)
      halalBg: L.greenBg, halalFg: L.greenDark, halalIcon: L.green,
      warnBg: L.yellowBg, warnFg: L.yellowDark, warnIcon: L.yellow,
      expiredBg: L.amberBg, expiredFg: L.amberDark, expiredIcon: L.amber,
      haramBg: L.redBg, haramFg: L.redDark, haramIcon: L.red, haramSolid: L.red, haramSolidFg: L.textOnBrand,
      doubtBg: L.amberBg, doubtFg: L.amberDark,
      unknownBg: A.bgSurface2, unknownFg: A.textSecondary,
      waterBg: L.blueBg, waterFg: L.blueDark, waterIcon: L.blue,

      // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
      answerLine: A.bgSurface2, answerHead: A.bgSurface, answerHeadLine: A.borderDefault, codeText: A.textSecondary, link: L.blueDark,
      feedbackNegative: L.red,
      quoteHalalBar: hexAlpha(L.green, 0.45), quoteWarnBar: hexAlpha(L.amber, 0.55), quoteHaramBar: hexAlpha(L.red, 0.5), quoteNeutralBar: A.borderDefault,

      // 6. Навигация және жолақтар
      tabActiveBg: A.soft, tabIcon: A.textTertiary, tabIconActive: A.tabIcon,
      iconMenu: A.textPrimary, iconPlus: A.textPrimary, iconMic: A.textSecondary, iconSend: A.textTertiary,
      homeIndicator: A.textPrimary,
    };
  }
  const D = PALETTE.dark;
  return {
    // 1. Беттер мен шекаралар
    bgBase: A.bgBase, bgSurface: A.bgSurface, bgSurface2: A.bgSurface2, bgOverlay: A.bgOverlay,
    cardSurface: A.bgSurface, photoEmpty: A.bgSurface2, heroEmpty: A.bgSurface,
    scrim: hexAlpha(A.bgOverlay, 0.50), scrimStrong: hexAlpha(A.bgOverlay, 0.65),
    textPrimary: A.textPrimary, textSecondary: A.textSecondary, textTertiary: A.textTertiary, textOnBrand: A.onBrand,
    borderDefault: A.borderDefault, borderStrong: A.borderStrong,

    // 2. Акцент және негізгі батырмалар
    brandPrimary: A.main, brandPrimaryDark: A.dark, brandSoft: A.soft, brandSoftFg: A.softFg,
    brandAccent: D.yellow, brandLink: A.brandLink,
    tonalBg: A.main, tonalFg: A.onBrand,
    routeSolid: A.routeSolid, routeSolidFg: A.routeSolidFg,
    scannerFrame: A.scannerFrame,

    // 3. Чат және интерактив
    bubbleUser: A.soft, bubbleHeld: A.held,
    blue: D.blue, textOnBlue: D.textOnBrand,
    select: A.held,

    // 4. ҚМДБ halaldamu.kz ресми мәртебе палитрасы (өзгермейді)
    halalBg: D.greenBg, halalFg: D.greenText, halalIcon: D.green,
    warnBg: D.yellowBg, warnFg: D.yellowText, warnIcon: D.yellow,
    expiredBg: D.amberBg, expiredFg: D.amberText, expiredIcon: D.amber,
    haramBg: D.redBg, haramFg: D.redText, haramIcon: D.red, haramSolid: D.red, haramSolidFg: '#FFFFFF',
    doubtBg: D.amberBg, doubtFg: D.amberText,
    unknownBg: A.bgSurface2, unknownFg: A.textSecondary,
    waterBg: D.blueBg, waterFg: D.blueText, waterIcon: D.blue,

    // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
    answerLine: A.borderDefault, answerHead: A.bgSurface, answerHeadLine: A.borderStrong, codeText: A.textSecondary, link: D.blueText,
    feedbackNegative: D.red,
    quoteHalalBar: hexAlpha(D.green, 0.45), quoteWarnBar: hexAlpha(D.amber, 0.5), quoteHaramBar: hexAlpha(D.red, 0.48), quoteNeutralBar: 'rgba(255, 255, 255, 0.16)',

    // 6. Навигация және жолақтар
    tabActiveBg: A.soft, tabIcon: A.textTertiary, tabIconActive: A.tabIcon,
    iconMenu: A.textPrimary, iconPlus: A.textPrimary, iconMic: A.textSecondary, iconSend: A.textTertiary,
    homeIndicator: A.textPrimary,
  };
}

export const THEMES: Record<AccentId, Record<ColorScheme, Colors>> = {
  green:   { light: buildColors('light', 'green'),   dark: buildColors('dark', 'green') },
  blue:    { light: buildColors('light', 'blue'),    dark: buildColors('dark', 'blue') },
  amber:   { light: buildColors('light', 'amber'),   dark: buildColors('dark', 'amber') },
  rose:    { light: buildColors('light', 'rose'),    dark: buildColors('dark', 'rose') },
  mono:    { light: buildColors('light', 'mono'),    dark: buildColors('dark', 'mono') },
  ramadan: { light: buildColors('light', 'ramadan'), dark: buildColors('dark', 'ramadan') },
};

export function getColors(scheme: ColorScheme, accent: AccentId = DEFAULT_ACCENT): Colors {
  return (THEMES[accent] ?? THEMES[DEFAULT_ACCENT])[scheme];
}

/** Әдепкі ҚМДБ жасыл палитрасы (status.ts, ShareCard.tsx, tiles.ts, scanTheme.ts үшін). */
export const colors: Record<ColorScheme, Colors> = THEMES[DEFAULT_ACCENT];

export const radius = { sm: 8, md: 14, lg: 18, xl: 28, pill: 999 } as const;
export const space = { 4: 4, 8: 8, 12: 12, 16: 16, 20: 20, 24: 24 } as const;

// Эталон экран (Figma кадры): 393×852. Жоғарғы inset эталонда 48 деп алынды.
export const REF = { width: 393, height: 852, insetTop: 48, tabBarHeight: 52, bottomReserve: 8 } as const;
