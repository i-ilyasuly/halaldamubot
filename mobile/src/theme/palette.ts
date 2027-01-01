// ============================================================================
// БІРЫҢҒАЙ ТҮСТЕР ОРТАЛЫҒЫ (Single Source of Truth)
// ============================================================================
// Қосымшадағы БАРЛЫҚ негізгі түстер осы бір файлдан басқарылады
// (иконкалардың жеке мағыналық түстері tiles.ts / hue.ts ішінде бөлек қалады).
//
// Осында бір түс кодын өзгертсеңіз — бүкіл қосымша (батырмалар, мәртебелер,
// чат, карта, сканер, кіру экраны, бөлісу карточкасы) бірден соған ауысады.
//
// Негізгі 4 ресми түс https://halaldamu.kz сайтының тірі CSS стилінен алынды:
//   • Жасыл (ҚМДБ бренд)       : #44AC36  (қоюы: #2A851E)
//   • Көк   (.reestr-active)   : #5593CD  (фоны: #E6F3FF)
//   • Сары  (.reestr-expired)  : #DC8D37  (фоны: #FFEAD2) · ескерту: #D29B00 (#FFF3C7)
//   • Қызыл (.reestr-stopped)  : #CD5555  (фоны: #FFE3DF)
// ============================================================================

export type ColorScheme = 'light' | 'dark';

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
    // 1. ҚМДБ halaldamu.kz ресми 4 түсі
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

    // 2. Беттер, мәтіндер мен шекаралар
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
    // 1. Түнгі режимдегі 4 halaldamu.kz түсі (қою фонда анық көрінуі үшін ашытылған)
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

    // 2. Түнгі беттер, мәтіндер мен шекаралар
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
