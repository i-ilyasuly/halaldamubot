// Halal Damu бірыңғай түстер жүйесі — барлық негізгі түстер palette.ts файлынан алынады.
import { hexAlpha, PALETTE, type ColorScheme } from './palette';

export type { ColorScheme };
export { PALETTE, hexAlpha };

const L = PALETTE.light;
const D = PALETTE.dark;

export const colors = {
  light: {
    // 1. Беттер мен шекаралар
    bgBase: L.bgBase, bgSurface: L.bgSurface, bgSurface2: L.bgSurface2, bgOverlay: L.bgOverlay,
    cardSurface: L.bgBase, photoEmpty: L.bgSurface2, heroEmpty: L.bgSurface2,
    scrim: hexAlpha(L.bgOverlay, 0.45), scrimStrong: hexAlpha(L.bgOverlay, 0.58),
    textPrimary: L.textPrimary, textSecondary: L.textSecondary, textTertiary: L.textTertiary, textOnBrand: L.textOnBrand,
    borderDefault: L.borderDefault, borderStrong: L.borderStrong,

    // 2. Бренд және негізгі батырмалар (ҚМДБ halaldamu.kz #44AC36)
    brandPrimary: L.green, brandPrimaryDark: L.greenDark, brandSoft: L.greenBg, brandAccent: L.yellow,
    tonalBg: L.green, tonalFg: L.textOnBrand,
    routeSolid: L.green, routeSolidFg: L.textOnBrand,

    // 3. Чат және интерактив
    bubbleUser: L.greenBg, bubbleHeld: L.greenHeld,
    blue: L.blue, textOnBlue: L.textOnBrand,
    select: L.greenHeld,

    // 4. ҚМДБ halaldamu.kz ресми мәртебе палитрасы (status.ts-пен 100% бірдей)
    halalBg: L.greenBg, halalFg: L.greenDark, halalIcon: L.green,
    warnBg: L.yellowBg, warnFg: L.yellowDark, warnIcon: L.yellow,
    expiredBg: L.amberBg, expiredFg: L.amberDark, expiredIcon: L.amber,
    haramBg: L.redBg, haramFg: L.redDark, haramIcon: L.red, haramSolid: L.red, haramSolidFg: L.textOnBrand,
    doubtBg: L.amberBg, doubtFg: L.amberDark,
    unknownBg: L.bgSurface2, unknownFg: L.textSecondary,
    waterBg: L.blueBg, waterFg: L.blueDark, waterIcon: L.blue,

    // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
    answerLine: L.bgSurface2, answerHead: L.bgSurface, answerHeadLine: L.borderDefault, codeText: L.textSecondary, link: L.blueDark,
    feedbackNegative: L.red,
    quoteHalalBar: hexAlpha(L.green, 0.45), quoteWarnBar: hexAlpha(L.amber, 0.55), quoteHaramBar: hexAlpha(L.red, 0.5), quoteNeutralBar: L.borderDefault,

    // 6. Навигация және жолақтар
    tabActiveBg: L.greenBg, tabIcon: L.textTertiary, tabIconActive: L.green,
    iconMenu: L.textPrimary, iconPlus: L.textPrimary, iconMic: L.textSecondary, iconSend: L.textTertiary,
    homeIndicator: L.textPrimary,
  },
  dark: {
    // 1. Беттер мен шекаралар
    bgBase: D.bgBase, bgSurface: D.bgSurface, bgSurface2: D.bgSurface2, bgOverlay: D.bgOverlay,
    cardSurface: D.bgSurface, photoEmpty: D.bgSurface2, heroEmpty: D.bgSurface,
    scrim: hexAlpha(D.bgOverlay, 0.50), scrimStrong: hexAlpha(D.bgOverlay, 0.65),
    textPrimary: D.textPrimary, textSecondary: D.textSecondary, textTertiary: D.textTertiary, textOnBrand: D.textOnBrand,
    borderDefault: D.borderDefault, borderStrong: D.borderStrong,

    // 2. Бренд және негізгі батырмалар
    brandPrimary: D.green, brandPrimaryDark: D.greenDark, brandSoft: D.greenBg, brandAccent: D.yellow,
    tonalBg: D.green, tonalFg: D.textOnBrand,
    routeSolid: D.greenDark, routeSolidFg: '#FFFFFF',

    // 3. Чат және интерактив
    bubbleUser: D.greenBg, bubbleHeld: D.greenHeld,
    blue: D.blue, textOnBlue: D.textOnBrand,
    select: D.greenHeld,

    // 4. ҚМДБ halaldamu.kz ресми мәртебе палитрасы
    halalBg: D.greenBg, halalFg: D.greenText, halalIcon: D.green,
    warnBg: D.yellowBg, warnFg: D.yellowText, warnIcon: D.yellow,
    expiredBg: D.amberBg, expiredFg: D.amberText, expiredIcon: D.amber,
    haramBg: D.redBg, haramFg: D.redText, haramIcon: D.red, haramSolid: D.red, haramSolidFg: '#FFFFFF',
    doubtBg: D.amberBg, doubtFg: D.amberText,
    unknownBg: D.bgSurface2, unknownFg: D.textSecondary,
    waterBg: D.blueBg, waterFg: D.blueText, waterIcon: D.blue,

    // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
    answerLine: D.borderDefault, answerHead: D.bgSurface, answerHeadLine: D.borderStrong, codeText: D.textSecondary, link: D.blueText,
    feedbackNegative: D.red,
    quoteHalalBar: hexAlpha(D.green, 0.45), quoteWarnBar: hexAlpha(D.amber, 0.5), quoteHaramBar: hexAlpha(D.red, 0.48), quoteNeutralBar: 'rgba(255, 255, 255, 0.16)',

    // 6. Навигация және жолақтар
    tabActiveBg: D.greenBg, tabIcon: D.textTertiary, tabIconActive: D.green,
    iconMenu: D.textPrimary, iconPlus: D.textPrimary, iconMic: D.textSecondary, iconSend: D.textTertiary,
    homeIndicator: D.textPrimary,
  },
} as const;

export type Colors = { [K in keyof typeof colors.light]: string };

export const radius = { sm: 8, md: 14, lg: 18, xl: 28, pill: 999 } as const;
export const space = { 4: 4, 8: 8, 12: 12, 16: 16, 20: 20, 24: 24 } as const;

// Эталон экран (Figma кадры): 393×852. Жоғарғы inset эталонда 48 деп алынды.
export const REF = { width: 393, height: 852, insetTop: 48, tabBarHeight: 52, bottomReserve: 8 } as const;
