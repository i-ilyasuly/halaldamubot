import type { ColorScheme } from '../theme/tokens';

// Сканер түстері: қосымшадағы STATUS палитрасымен бірыңғай — «Базада жоқ» қызыл емес (бейтарап сұр), харам/шошқа еті ғана дабыл қызылы.
export type ScanTone = 'halal' | 'soon' | 'expired' | 'haram' | 'missing' | 'searching';

export const scanColors = {
  light: {
    camBg: '#b8b8be', shelf: '#a4a4ab',
    phBarBg: '#e8e8ea', phBarline: '#777777', qrBg: '#f2f2f4', qrLine: '#55555b',
    floatBg: '#ffffff', floatShadow: 'rgba(0,0,0,0.14)',
    cardBg: '#ffffff', cardShadow: 'rgba(0,0,0,0.12)', cardImg: '#e6eae6', cardImgIcon: '#a5a5ad',
    title: '#111111', sub: '#5c5c63',
    logoBg: '#ddf3e2',
    marker: { halal: '#ddf3e2', soon: '#fff3c7', expired: '#ffead2', haram: '#ffe3df', missing: '#ececef', searching: '#ddf3e2' } as Record<ScanTone, string>,
    markerText: '#111111',
    badgeText: { halal: '#ffffff', soon: '#111111', expired: '#ffffff', haram: '#ffffff', missing: '#ffffff', searching: '#111111' } as Record<ScanTone, string>,
  },
  dark: {
    camBg: '#17171a', shelf: '#222226',
    phBarBg: '#55555b', phBarline: '#999999', qrBg: '#2c2c30', qrLine: '#9a9aa2',
    floatBg: '#1c1c1e', floatShadow: 'rgba(0,0,0,0.5)',
    cardBg: '#1c1c1e', cardShadow: 'rgba(0,0,0,0.5)', cardImg: '#2a2e2a', cardImgIcon: '#6d6d75',
    title: '#f5f5f7', sub: '#aeb3b0',
    logoBg: '#16321f',
    marker: { halal: '#16321f', soon: '#3a3110', expired: '#3a2a14', haram: '#3d1e1c', missing: '#2a302d', searching: '#16321f' } as Record<ScanTone, string>,
    markerText: '#ffffff',
    badgeText: { halal: '#ffffff', soon: '#111111', expired: '#ffffff', haram: '#ffffff', missing: '#ffffff', searching: '#111111' } as Record<ScanTone, string>,
  },
} as const;

export const scanTone: Record<ScanTone, string> = {
  halal: '#44ac36', soon: '#d29b00', expired: '#dc8d37', haram: '#cd3636', missing: '#5c636a', searching: '#ffffff',
};
// Белгі мәтінінің түсі: сары мен «іздеп жатыр» — қара, қалғаны — ақ.
export const labelText: Record<ScanTone, string> = {
  halal: '#ffffff', soon: '#111111', expired: '#ffffff', haram: '#ffffff', missing: '#ffffff', searching: '#111111',
};
export const labelBg: Record<ScanTone, string> = { ...scanTone };

export const ph = {
  light: ['#8e9ba8', '#7fa890', '#a8917f', '#a8809c'],
  dark: ['#3a434d', '#37493f', '#4a3f37', '#4a3745'],
} as const;
export type Scheme = ColorScheme;
