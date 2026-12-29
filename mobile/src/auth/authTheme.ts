import type { ColorScheme } from '../theme/tokens';

// Кіру экрандарының түстері: Halal ma? ашық жалбыз фоны + көк Telegram батырмасы (Патша, 2026-12-29).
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
    stageTop: '#edf8f0',
    stageMid: '#f7fbf8',
    halo: 'rgba(68,172,54,0.10)',
    tgBg: '#e3f4fe',
    tgFg: '#126ea3',
    tgBorder: 'rgba(42,171,238,0.30)',
    segOn: '#1f7a3e',
    segOff: '#d9dde0',
    greenBtn: '#1f7a3e',
    greenBtnFg: '#ffffff',
    greenSoft: '#ddf3e2',
    greenFg: '#1f7a3e',
    greenIcon: '#44ac36',
    errSoft: '#ffe3df',
    errFg: '#b53a3a',
    blueAccent: '#2aabee',
  },
  dark: {
    stageTop: '#122018',
    stageMid: '#0f1612',
    halo: 'rgba(92,196,111,0.14)',
    tgBg: '#132b3d',
    tgFg: '#7fcaff',
    tgBorder: 'rgba(91,197,248,0.28)',
    segOn: '#5cc46f',
    segOff: '#2e3532',
    greenBtn: '#5cc46f',
    greenBtnFg: '#0e1110',
    greenSoft: '#16321f',
    greenFg: '#8fe0a6',
    greenIcon: '#5cc46f',
    errSoft: '#3d1e1c',
    errFg: '#f5a7a1',
    blueAccent: '#5bc5f8',
  },
};
