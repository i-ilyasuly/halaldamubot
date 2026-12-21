import type { ColorScheme } from '../theme/tokens';

// Figma «Сканер» көріністерінің түстері (HD Tokens-ке байланбаған, күндізгі/түнгі әртүрлі).
export type ScanTone = 'halal' | 'soon' | 'expired' | 'missing' | 'searching';

export const scanColors = {
  light: {
    camBg: '#b8b8be', shelf: '#a4a4ab',
    phBarBg: '#e8e8ea', phBarline: '#777777', qrBg: '#f2f2f4', qrLine: '#55555b',
    floatBg: '#ffffff', floatShadow: 'rgba(0,0,0,0.14)',
    cardBg: '#ffffff', cardShadow: 'rgba(0,0,0,0.12)', cardImg: '#e6eae6', cardImgIcon: '#a5a5ad',
    title: '#111111', sub: '#5c5c63',
    logoBg: '#cdebd6',
    marker: { halal: '#cdebd6', soon: '#fbe7a0', expired: '#f6c6c2', missing: '#f6c6c2', searching: '#cdebd6' } as Record<ScanTone, string>,
    markerText: '#111111',
    badgeText: { halal: '#ffffff', soon: '#111111', expired: '#ffffff', missing: '#ffffff', searching: '#111111' } as Record<ScanTone, string>,
  },
  dark: {
    camBg: '#17171a', shelf: '#222226',
    phBarBg: '#55555b', phBarline: '#999999', qrBg: '#2c2c30', qrLine: '#9a9aa2',
    floatBg: '#1c1c1e', floatShadow: 'rgba(0,0,0,0.5)',
    cardBg: '#1c1c1e', cardShadow: 'rgba(0,0,0,0.5)', cardImg: '#2a2e2a', cardImgIcon: '#6d6d75',
    title: '#f5f5f7', sub: '#aeb3b0',
    logoBg: '#1e5a30',
    marker: { halal: '#1e5a30', soon: '#5a4710', expired: '#6b2222', missing: '#6b2222', searching: '#1e5a30' } as Record<ScanTone, string>,
    markerText: '#ffffff',
    badgeText: { halal: '#ffffff', soon: '#111111', expired: '#ffffff', missing: '#ffffff', searching: '#111111' } as Record<ScanTone, string>,
  },
} as const;

export const scanTone: Record<ScanTone, string> = {
  halal: '#1f9d55', soon: '#e0a700', expired: '#d1453b', missing: '#d1453b', searching: '#ffffff',
};
// Белгі мәтінінің түсі: сары мен «іздеп жатыр» — қара, қалғаны — ақ (Figma бойынша).
export const labelText: Record<ScanTone, string> = {
  halal: '#ffffff', soon: '#111111', expired: '#ffffff', missing: '#ffffff', searching: '#111111',
};
export const labelBg: Record<ScanTone, string> = { ...scanTone };

export const ph = {
  light: ['#8e9ba8', '#7fa890', '#a8917f', '#a8809c'],
  dark: ['#3a434d', '#37493f', '#4a3f37', '#4a3745'],
} as const;
export type Scheme = ColorScheme;
