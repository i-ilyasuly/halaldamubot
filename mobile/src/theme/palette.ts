// ============================================================================
// БІРЫҢҒАЙ ТҮСТЕР ОРТАЛЫҒЫ (Single Source of Truth)
// ============================================================================
// Қосымшадағы БАРЛЫҚ негізгі түстер осы бір файлдан басқарылады
// (иконкалардың жеке мағыналық түстері tiles.ts / hue.ts ішінде бөлек қалады).
//
// 1. Статус / Бағдаршам түстері (PALETTE) — ҚМДБ halaldamu.kz ресми 4 түсі,
//    пайдаланушы таңдаған акцентке тәуелсіз, шатастырмау үшін ЕШҚАШАН өзгермейді:
//      • Жасыл (Халал / Белсенді) : #44AC36  (қоюы: #2A851E)
//      • Көк   (.reestr-active)   : #5593CD  (фоны: #E6F3FF)
//      • Сары  (.reestr-expired)  : #DC8D37  (фоны: #FFEAD2) · ескерту: #D29B00 (#FFF3C7)
//      • Қызыл (.reestr-stopped)  : #CD5555  (фоны: #FFE3DF)
//
// 2. Акцент тақырыптары (ACCENT_PALETTES) — пайдаланушы таңдайтын 6 реңк:
//    green | blue | amber | rose | mono | ramadan (маусымдық сынақ)
//    Әр акценттің өз 2–3 % жұмсақ фон реңкі мен WCAG AA контрасты бар.
// ============================================================================

export type ColorScheme = 'light' | 'dark';
export type AccentId = 'green' | 'blue' | 'amber' | 'rose' | 'mono' | 'ramadan';

export const DEFAULT_ACCENT: AccentId = 'green';

/** Маусымдық тақырыптарды (Рамазан алтыны) көрсету жалаушасы — Рамазанға дейін жасыру үшін false етсеңіз жеткілікті. */
export const SHOW_SEASONAL_ACCENTS = true;

/** Hex түсті (#RRGGBB) берілген мөлдірлікпен rgba(...) күйіне ауыстырады. */
export function hexAlpha(hex: string, a: number): string {
  const clean = hex.replace('#', '');
  const full = clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean;
  const r = parseInt(full.slice(0, 2), 16);
  const g = parseInt(full.slice(2, 4), 16);
  const b = parseInt(full.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${a})`;
}

export const PALETTE = {
  light: {
    // 1. ҚМДБ halaldamu.kz ресми 4 статус түсі (өзгермейді)
    green:      '#44AC36', // Негізгі жасыл (halaldamu.kz батырмалары мен белгілері)
    greenDark:  '#2A851E', // Қою жасыл (мәтін контрасты ≥ 4.5:1 және hover, halaldamu.kz)
    greenBg:    '#E5F5E3', // Жұмсақ жасыл фон (белгілер мен чат көпіршігі)
    greenHeld:  '#C6E9C2', // Басылған/белгіленген жасыл фон

    blue:       '#5593CD', // «Белсенді» көк түсі (.reestr-active, halaldamu.kz)
    blueDark:   '#2B6AA3', // Қою көк (сілтеме мен мәтін контрасты)
    blueBg:     '#E6F3FF', // Көк жұмсақ фон (.reestr-active, halaldamu.kz)

    red:        '#CD5555', // «Тоқтатылған» қызыл түсі (.reestr-stopped, halaldamu.kz)
    redDark:    '#A63333', // Қою қызыл (мәтін контрасты)
    redBg:      '#FFE3DF', // Қызыл жұмсақ фон (.reestr-stopped, halaldamu.kz)

    amber:      '#DC8D37', // «Мерзімі өткен» сарғылт түсі (.reestr-expired, halaldamu.kz)
    amberDark:  '#94540C', // Қою сарғылт (мәтін контрасты)
    amberBg:    '#FFEAD2', // Сарғылт жұмсақ фон (.reestr-expired, halaldamu.kz)

    yellow:     '#D29B00', // «Жақында бітеді» сары түсі
    yellowDark: '#765600', // Қою сары (мәтін контрасты)
    yellowBg:   '#FFF3C7', // Сары жұмсақ фон

    // 2. Әдепкі беттер, мәтіндер мен шекаралар (жасыл реңк)
    bgBase:        '#FFFFFF',
    bgSurface:     '#F4F7F4',
    bgSurface2:    '#E9EFE9',
    bgOverlay:     '#121812',
    textPrimary:   '#121812',
    textSecondary: '#525E53',
    textTertiary:  '#6B786C',
    textOnBrand:   '#FFFFFF',
    borderDefault: '#DFE7DF',
    borderStrong:  '#C5D1C5',
  },
  dark: {
    // 1. Түнгі режимдегі 4 halaldamu.kz статус түсі (қою фонда анық көрінуі үшін ашытылған)
    green:      '#5CC44E',
    greenDark:  '#44AC36',
    greenText:  '#92E687',
    greenBg:    '#153318',
    greenHeld:  '#1F4B23',

    blue:       '#6FADE6',
    blueText:   '#9BC8F2',
    blueBg:     '#122A3E',

    red:        '#E87A75',
    redText:    '#F7ABA7',
    redBg:      '#3D1C1B',

    amber:      '#E8A04E',
    amberText:  '#F5C082',
    amberBg:    '#3B2812',

    yellow:     '#E5BC3A',
    yellowText: '#F2D06B',
    yellowBg:   '#382E0E',

    // 2. Әдепкі түнгі беттер, мәтіндер мен шекаралар
    bgBase:        '#0D110E',
    bgSurface:     '#151B16',
    bgSurface2:    '#1E2620',
    bgOverlay:     '#000000',
    textPrimary:   '#EFF4F0',
    textSecondary: '#A5B2A6',
    textTertiary:  '#859387',
    textOnBrand:   '#071308',
    borderDefault: '#273128',
    borderStrong:  '#384539',
  },
} as const;

export type AccentSchemeTokens = {
  main: string;          // Негізгі акцент (батырмалар, toggle, слайдер)
  dark: string;          // Қою акцент (hover / pressed)
  soft: string;          // Жұмсақ фон (чат көпіршігі, таб-таблетка, чиптер)
  softFg: string;        // Жұмсақ фондағы мәтін мен иконка (WCAG AA)
  held: string;          // Ұзақ басқандағы / мәтін белгілеу фоны
  onBrand: string;       // Негізгі акцент батырмасының үстіндегі мәтін
  tabIcon: string;       // Белсенді таб иконкасының түсі
  routeSolid: string;    // Мекеме бетіндегі негізгі «Бағыт» батырмасы
  routeSolidFg: string;  // «Бағыт» батырмасындағы мәтін мен иконка
  brandLink: string;     // Чат жауабындағы басылатын бренд атауы
  scannerFrame: string;  // Сканер нысана бұрыштары (қара тақырыпта — ақ)
  // Әр акцентке сай 2–3 % нәзік бет реңкі
  bgBase: string;
  bgSurface: string;
  bgSurface2: string;
  bgOverlay: string;
  textPrimary: string;
  textSecondary: string;
  textTertiary: string;
  borderDefault: string;
  borderStrong: string;
};

export const ACCENT_PALETTES: Record<AccentId, Record<ColorScheme, AccentSchemeTokens>> = {
  // 1. Жасыл — ҚМДБ Halal Damu негізгі бренд түсі (әдепкі)
  green: {
    light: {
      main: '#44AC36', dark: '#2A851E', soft: '#E5F5E3', softFg: '#2A851E', held: '#C6E9C2',
      onBrand: '#FFFFFF', tabIcon: '#44AC36', routeSolid: '#44AC36', routeSolidFg: '#FFFFFF',
      brandLink: '#2A851E', scannerFrame: '#44AC36',
      bgBase: '#FFFFFF', bgSurface: '#F4F7F4', bgSurface2: '#E9EFE9', bgOverlay: '#121812',
      textPrimary: '#121812', textSecondary: '#525E53', textTertiary: '#6B786C',
      borderDefault: '#DFE7DF', borderStrong: '#C5D1C5',
    },
    dark: {
      main: '#5CC44E', dark: '#44AC36', soft: '#153318', softFg: '#92E687', held: '#1F4B23',
      onBrand: '#071308', tabIcon: '#5CC44E', routeSolid: '#44AC36', routeSolidFg: '#FFFFFF',
      brandLink: '#92E687', scannerFrame: '#5CC44E',
      bgBase: '#0D110E', bgSurface: '#151B16', bgSurface2: '#1E2620', bgOverlay: '#000000',
      textPrimary: '#EFF4F0', textSecondary: '#A5B2A6', textTertiary: '#859387',
      borderDefault: '#273128', borderStrong: '#384539',
    },
  },

  // 2. Көк — ҚМДБ halaldamu.kz «Белсенді» (.reestr-active) көк түсі
  blue: {
    light: {
      main: '#5593CD', dark: '#2B6AA3', soft: '#E6F3FF', softFg: '#2B6AA3', held: '#C5E1FC',
      onBrand: '#FFFFFF', tabIcon: '#4784BF', routeSolid: '#5593CD', routeSolidFg: '#FFFFFF',
      brandLink: '#2B6AA3', scannerFrame: '#5593CD',
      bgBase: '#FFFFFF', bgSurface: '#F3F6FA', bgSurface2: '#E8EFF7', bgOverlay: '#10151C',
      textPrimary: '#11161C', textSecondary: '#4E5A68', textTertiary: '#677483',
      borderDefault: '#DCE5F0', borderStrong: '#C2D0E0',
    },
    dark: {
      main: '#6FADE6', dark: '#3B79B4', soft: '#122A3E', softFg: '#9BC8F2', held: '#1B3E5C',
      onBrand: '#07131E', tabIcon: '#6FADE6', routeSolid: '#3B79B4', routeSolidFg: '#FFFFFF',
      brandLink: '#9BC8F2', scannerFrame: '#6FADE6',
      bgBase: '#0C1015', bgSurface: '#131922', bgSurface2: '#1C2430', bgOverlay: '#000000',
      textPrimary: '#EEF3F8', textSecondary: '#A3B0BE', textTertiary: '#8290A0',
      borderDefault: '#253040', borderStrong: '#354357',
    },
  },

  // 3. Янтарь — ҚМДБ halaldamu.kz жылы янтарь-сарысы (.reestr-expired #DC8D37)
  amber: {
    light: {
      main: '#DC8D37', dark: '#94540C', soft: '#FFEAD2', softFg: '#94540C', held: '#FCD5A8',
      onBrand: '#261504', tabIcon: '#C4751D', routeSolid: '#DC8D37', routeSolidFg: '#261504',
      brandLink: '#94540C', scannerFrame: '#E59B46',
      bgBase: '#FFFFFF', bgSurface: '#FAF7F2', bgSurface2: '#F2EBE0', bgOverlay: '#1B150E',
      textPrimary: '#1A1510', textSecondary: '#61574C', textTertiary: '#7A6F62',
      borderDefault: '#E8DFD1', borderStrong: '#D6C8B4',
    },
    dark: {
      main: '#E8A04E', dark: '#C2741E', soft: '#3B2812', softFg: '#F5C082', held: '#523819',
      onBrand: '#1F1203', tabIcon: '#E8A04E', routeSolid: '#E8A04E', routeSolidFg: '#1F1203',
      brandLink: '#F5C082', scannerFrame: '#E8A04E',
      bgBase: '#13100C', bgSurface: '#1C1712', bgSurface2: '#262019', bgOverlay: '#000000',
      textPrimary: '#F5F1EC', textSecondary: '#B5ABA0', textTertiary: '#93887C',
      borderDefault: '#332B22', borderStrong: '#473C30',
    },
  },

  // 4. Қызғылт — ҚМДБ қанықтық заңдылығымен жасалған Dusty Rose (қызылмен шатаспайды)
  rose: {
    light: {
      main: '#D15B8F', dark: '#A13064', soft: '#FDEBF3', softFg: '#A13064', held: '#F8CCE0',
      onBrand: '#FFFFFF', tabIcon: '#C64C82', routeSolid: '#D15B8F', routeSolidFg: '#FFFFFF',
      brandLink: '#A13064', scannerFrame: '#E26EA2',
      bgBase: '#FFFFFF', bgSurface: '#FBF4F7', bgSurface2: '#F3E8EE', bgOverlay: '#1B1116',
      textPrimary: '#1A1216', textSecondary: '#63525B', textTertiary: '#7C6A73',
      borderDefault: '#EBDCE4', borderStrong: '#D9C2CE',
    },
    dark: {
      main: '#E87DAA', dark: '#C2477D', soft: '#381828', softFg: '#F9B6D3', held: '#52243B',
      onBrand: '#210914', tabIcon: '#E87DAA', routeSolid: '#C2477D', routeSolidFg: '#FFFFFF',
      brandLink: '#F9B6D3', scannerFrame: '#E87DAA',
      bgBase: '#140D11', bgSurface: '#1E141A', bgSurface2: '#281C23', bgOverlay: '#000000',
      textPrimary: '#F6EFF3', textSecondary: '#B8A6AF', textTertiary: '#96848D',
      borderDefault: '#362630', borderStrong: '#4A3542',
    },
  },

  // 5. Қара — Таза монохром (түнде ақ-күміске ақылды инверсия, бренд сілтемесі — қою көк)
  mono: {
    light: {
      main: '#181B18', dark: '#121412', soft: '#ECEEEF', softFg: '#181B18', held: '#DCDFE2',
      onBrand: '#FFFFFF', tabIcon: '#181B18', routeSolid: '#181B18', routeSolidFg: '#FFFFFF',
      brandLink: '#2B6AA3', scannerFrame: '#FFFFFF',
      bgBase: '#FFFFFF', bgSurface: '#F5F5F6', bgSurface2: '#EBECEE', bgOverlay: '#111214',
      textPrimary: '#121214', textSecondary: '#56585D', textTertiary: '#707379',
      borderDefault: '#E1E2E5', borderStrong: '#C8CACF',
    },
    dark: {
      main: '#EFF2F0', dark: '#D5DAD7', soft: '#242528', softFg: '#EFF2F0', held: '#34363B',
      onBrand: '#101210', tabIcon: '#EFF2F0', routeSolid: '#EFF2F0', routeSolidFg: '#101210',
      brandLink: '#8ABAE8', scannerFrame: '#FFFFFF',
      bgBase: '#0D0D0E', bgSurface: '#161618', bgSurface2: '#202023', bgOverlay: '#000000',
      textPrimary: '#F2F2F4', textSecondary: '#A8AAB0', textTertiary: '#878990',
      borderDefault: '#2A2A2E', borderStrong: '#3C3C42',
    },
  },

  // 6. Рамазан — Маусымдық алтын-обсидиан тақырыбы (сынақ күйінде; SHOW_SEASONAL_ACCENTS арқылы басқарылады)
  ramadan: {
    light: {
      main: '#C8961E', dark: '#7E5904', soft: '#FBF1D4', softFg: '#7E5904', held: '#F3DF9F',
      onBrand: '#211602', tabIcon: '#B0800E', routeSolid: '#C8961E', routeSolidFg: '#211602',
      brandLink: '#7E5904', scannerFrame: '#E0AF35',
      bgBase: '#FFFFFF', bgSurface: '#FAF8F2', bgSurface2: '#F3EDE0', bgOverlay: '#1A160B',
      textPrimary: '#1A160D', textSecondary: '#615A49', textTertiary: '#7A725E',
      borderDefault: '#E9E0CC', borderStrong: '#D5C8AC',
    },
    dark: {
      main: '#E6BA4C', dark: '#BA8914', soft: '#31260D', softFg: '#F6D986', held: '#473714',
      onBrand: '#1B1302', tabIcon: '#E6BA4C', routeSolid: '#E6BA4C', routeSolidFg: '#1B1302',
      brandLink: '#F6D986', scannerFrame: '#E6BA4C',
      bgBase: '#100E0A', bgSurface: '#181510', bgSurface2: '#231F17', bgOverlay: '#000000',
      textPrimary: '#F6F2E8', textSecondary: '#B7AF9C', textTertiary: '#948C79',
      borderDefault: '#302A1F', borderStrong: '#443C2C',
    },
  },
};

export type AccentMeta = {
  id: AccentId;
  swatch: string;
  swatchDark: string;
  check: string;
  checkDark: string;
  seasonal?: boolean;
};

export const ACCENT_LIST: readonly AccentMeta[] = [
  { id: 'green',   swatch: '#44AC36', swatchDark: '#5CC44E', check: '#FFFFFF', checkDark: '#071308' },
  { id: 'blue',    swatch: '#5593CD', swatchDark: '#6FADE6', check: '#FFFFFF', checkDark: '#07131E' },
  { id: 'amber',   swatch: '#DC8D37', swatchDark: '#E8A04E', check: '#261504', checkDark: '#1F1203' },
  { id: 'rose',    swatch: '#D15B8F', swatchDark: '#E87DAA', check: '#FFFFFF', checkDark: '#210914' },
  { id: 'mono',    swatch: '#181B18', swatchDark: '#EFF2F0', check: '#FFFFFF', checkDark: '#101210' },
  { id: 'ramadan', swatch: '#C8961E', swatchDark: '#E6BA4C', check: '#211602', checkDark: '#1B1302', seasonal: true },
];

export const VISIBLE_ACCENTS: readonly AccentMeta[] = ACCENT_LIST.filter(
  (item) => !item.seasonal || SHOW_SEASONAL_ACCENTS,
);

export function isAccentId(v: unknown): v is AccentId {
  return typeof v === 'string' && v in ACCENT_PALETTES;
}

export function resolveAccent(v: unknown): AccentId {
  if (!isAccentId(v)) return DEFAULT_ACCENT;
  const meta = ACCENT_LIST.find((x) => x.id === v);
  if (meta?.seasonal && !SHOW_SEASONAL_ACCENTS) return DEFAULT_ACCENT;
  return v;
}
