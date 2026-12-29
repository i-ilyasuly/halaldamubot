// Figma «HD Tokens» (Light / Dark) — мәндер файлдан сөзбе-сөз көшірілген.
export type ColorScheme = 'light' | 'dark';

export const colors = {
  light: {
    bgBase: '#ffffff', bgSurface: '#f5f5f7', bgSurface2: '#ececef', bgOverlay: '#111111',
    textPrimary: '#111111', textSecondary: '#5c5c63', textTertiary: '#707078', textOnBrand: '#ffffff',
    borderDefault: '#e3e3e8', borderStrong: '#c9c9d0',
    brandPrimary: '#111111', brandPrimaryDark: '#000000', brandSoft: '#ececef', brandAccent: '#e3a800',
    bubbleUser: '#ddf3e2', bubbleHeld: '#c5e8cd', // «Белсенді» белгісінің жасыл фоны (Патша, 2026-12-29)
    blue: '#5593cd', textOnBlue: '#ffffff', // «картадан көру» түймесі: сайттағы көк (Патша, 2026-12-28)
    select: '#bfe9cd', halalBg: '#d9f2e1', halalFg: '#0b6b2e', warnBg: '#ffefb0', warnFg: '#6b4a00',
    expiredBg: '#fbd9d5', expiredFg: '#9a1f16', haramBg: '#8e1b16', haramFg: '#ffffff',
    doubtBg: '#ffe2c4', doubtFg: '#8a4300', unknownBg: '#e6e6ea', unknownFg: '#4a4a52',
    // Жауап мәтіні: кесте, дәйексөз, код, сілтеме.
    answerLine: '#f0f0f1', answerHead: '#f0f0f1', answerHeadLine: '#e3e3e5', codeText: '#41516b', link: '#1f5583',
    feedbackNegative: '#d1453b',
    // Түймелер ақ-қара (Патша 2026-12-22): күндіз қара фон/ақ жазу, түнде керісінше.
    tonalBg: '#111111', tonalFg: '#ffffff',
    // Figma-да айнымалыға байланбаған (бірақ күндізгі/түнгі әртүрлі) мәндер:
    tabActiveBg: '#ededf0', tabIcon: '#9a9aa2', tabIconActive: '#111111',
    iconMenu: '#111111', iconPlus: '#111111', iconMic: '#5c5c63', iconSend: '#707078',
    homeIndicator: '#111111',
  },
  dark: {
    bgBase: '#0e1110', bgSurface: '#181c1a', bgSurface2: '#222826', bgOverlay: '#000000',
    textPrimary: '#f2f4f3', textSecondary: '#aeb3b0', textTertiary: '#8e9491', textOnBrand: '#111111',
    borderDefault: '#2c3330', borderStrong: '#3e4642',
    brandPrimary: '#f2f4f3', brandPrimaryDark: '#d8dbd9', brandSoft: '#222826', brandAccent: '#f2bc1a',
    bubbleUser: '#16321f', bubbleHeld: '#20472d', blue: '#6fade6', textOnBlue: '#0e1110',
    select: '#1f5c36', halalBg: '#123a21', halalFg: '#86e6a8', warnBg: '#4a3a08', warnFg: '#f6d365',
    expiredBg: '#4f1a16', expiredFg: '#ffaaa2', haramBg: '#b3261e', haramFg: '#ffffff',
    doubtBg: '#4d2d0e', doubtFg: '#ffc58a', unknownBg: '#2a302d', unknownFg: '#c9cecb',
    answerLine: '#262d2a', answerHead: '#222826', answerHeadLine: '#333b37', codeText: '#b4c3dc', link: '#8fbce6',
    feedbackNegative: '#ff7a70',
    tonalBg: '#f2f4f3', tonalFg: '#111111',
    tabActiveBg: '#2e2e32', tabIcon: '#7a7a82', tabIconActive: '#f5f5f7',
    iconMenu: '#f2f4f3', iconPlus: '#f2f4f3', iconMic: '#aeb3b0', iconSend: '#8e9491',
    homeIndicator: '#f5f5f7',
  },
} as const;

export type Colors = { [K in keyof typeof colors.light]: string };

export const radius = { sm: 8, md: 14, lg: 18, xl: 28, pill: 999 } as const;
export const space = { 4: 4, 8: 8, 12: 12, 16: 16, 20: 20, 24: 24 } as const;

// Эталон экран (Figma кадры): 393×852. Жоғарғы inset эталонда 48 деп алынды.
export const REF = { width: 393, height: 852, insetTop: 48, tabBarHeight: 52, bottomReserve: 8 } as const;
