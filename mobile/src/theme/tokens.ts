// Halal Damu Design System v2.0 — «Halal Sage & Emerald» бірыңғай түстер жүйесі (WCAG AA >= 4.5:1).
export type ColorScheme = 'light' | 'dark';

export const colors = {
  light: {
    // 1. Беттер мен шекаралар (Sage-бейтарап, біртұтас реңк)
    bgBase: '#ffffff', bgSurface: '#f3f6f4', bgSurface2: '#e8edea', bgOverlay: '#121815',
    cardSurface: '#ffffff', photoEmpty: '#e8edea', heroEmpty: '#e8edea',
    scrim: 'rgba(18, 24, 21, 0.45)', scrimStrong: 'rgba(18, 24, 21, 0.58)',
    textPrimary: '#121815', textSecondary: '#525e57', textTertiary: '#6b7870', textOnBrand: '#ffffff',
    borderDefault: '#dfe6e2', borderStrong: '#c5d0ca',

    // 2. Бренд және негізгі батырмалар (Бірыңғай Emerald шкаласы — #111111 алынып тасталды)
    brandPrimary: '#167943', brandPrimaryDark: '#116336', brandSoft: '#dcf2e4', brandAccent: '#d99000',
    tonalBg: '#167943', tonalFg: '#ffffff',
    routeSolid: '#167943', routeSolidFg: '#ffffff',

    // 3. Чат және интерактив
    bubbleUser: '#dcf2e4', bubbleHeld: '#bfe6ce',
    blue: '#2577b8', textOnBlue: '#ffffff',
    select: '#bfe6ce',

    // 4. ҚМДБ бірыңғай мәртебе палитрасы (status.ts-пен 100% бірдей)
    halalBg: '#dcf2e4', halalFg: '#116336', halalIcon: '#1b9a52',
    warnBg: '#fef3c7', warnFg: '#784d00', warnIcon: '#d99000',
    expiredBg: '#ffedd5', expiredFg: '#9a4708', expiredIcon: '#dd7a1d',
    haramBg: '#fee2e2', haramFg: '#991b1b', haramIcon: '#d64545', haramSolid: '#d64545', haramSolidFg: '#ffffff',
    doubtBg: '#ffedd5', doubtFg: '#9a4708',
    unknownBg: '#e8edea', unknownFg: '#525e57',
    waterBg: '#e0f2fe', waterFg: '#145385', waterIcon: '#2577b8',

    // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
    answerLine: '#e8edea', answerHead: '#f3f6f4', answerHeadLine: '#dfe6e2', codeText: '#384b41', link: '#145385',
    feedbackNegative: '#d64545',
    quoteHalalBar: '#9ce0b6', quoteWarnBar: '#f2cf7e', quoteHaramBar: '#f3b4b4', quoteNeutralBar: '#dfe6e2',

    // 6. Навигация және жолақтар
    tabActiveBg: '#dcf2e4', tabIcon: '#6b7870', tabIconActive: '#167943',
    iconMenu: '#121815', iconPlus: '#121815', iconMic: '#525e57', iconSend: '#6b7870',
    homeIndicator: '#121815',
  },
  dark: {
    // 1. Беттер мен шекаралар (Қою орман-sage, біртұтас реңк)
    bgBase: '#0d110f', bgSurface: '#151b18', bgSurface2: '#1e2622', bgOverlay: '#000000',
    cardSurface: '#151b18', photoEmpty: '#1e2622', heroEmpty: '#151b18',
    scrim: 'rgba(0, 0, 0, 0.50)', scrimStrong: 'rgba(0, 0, 0, 0.65)',
    textPrimary: '#eff4f1', textSecondary: '#a5b2ab', textTertiary: '#85938b', textOnBrand: '#07130c',
    borderDefault: '#27312c', borderStrong: '#38453e',

    // 2. Бренд және негізгі батырмалар (Бірыңғай Emerald шкаласы)
    brandPrimary: '#2ea862', brandPrimaryDark: '#238a4e', brandSoft: '#133321', brandAccent: '#eab308',
    tonalBg: '#2ea862', tonalFg: '#07130c',
    routeSolid: '#238a4e', routeSolidFg: '#ffffff',

    // 3. Чат және интерактив
    bubbleUser: '#133321', bubbleHeld: '#1b472e',
    blue: '#60a5fa', textOnBlue: '#07130c',
    select: '#1d5634',

    // 4. ҚМДБ бірыңғай мәртебе палитрасы (status.ts-пен 100% бірдей)
    halalBg: '#133321', halalFg: '#7ee2a8', halalIcon: '#45c47b',
    warnBg: '#382e0e', warnFg: '#fde047', warnIcon: '#eab308',
    expiredBg: '#3b2512', expiredFg: '#fdba74', expiredIcon: '#f59e0b',
    haramBg: '#3b1a1a', haramFg: '#fca5a5', haramIcon: '#f87171', haramSolid: '#dc4c4c', haramSolidFg: '#ffffff',
    doubtBg: '#3b2512', doubtFg: '#fdba74',
    unknownBg: '#1e2622', unknownFg: '#a5b2ab',
    waterBg: '#122b3d', waterFg: '#93c5fd', waterIcon: '#60a5fa',

    // 5. Жауап мәтіні: кесте, дәйексөз, код, сілтеме
    answerLine: '#232c27', answerHead: '#1a221e', answerHeadLine: '#2d3933', codeText: '#b4c9be', link: '#93c5fd',
    feedbackNegative: '#f87171',
    quoteHalalBar: 'rgba(74, 222, 128, 0.42)', quoteWarnBar: 'rgba(250, 204, 21, 0.45)', quoteHaramBar: 'rgba(248, 113, 113, 0.45)', quoteNeutralBar: 'rgba(255, 255, 255, 0.16)',

    // 6. Навигация және жолақтар
    tabActiveBg: '#133321', tabIcon: '#85938b', tabIconActive: '#45c47b',
    iconMenu: '#eff4f1', iconPlus: '#eff4f1', iconMic: '#a5b2ab', iconSend: '#85938b',
    homeIndicator: '#eff4f1',
  },
} as const;

export type Colors = { [K in keyof typeof colors.light]: string };

export const radius = { sm: 8, md: 14, lg: 18, xl: 28, pill: 999 } as const;
export const space = { 4: 4, 8: 8, 12: 12, 16: 16, 20: 20, 24: 24 } as const;

// Эталон экран (Figma кадры): 393×852. Жоғарғы inset эталонда 48 деп алынды.
export const REF = { width: 393, height: 852, insetTop: 48, tabBarHeight: 52, bottomReserve: 8 } as const;
