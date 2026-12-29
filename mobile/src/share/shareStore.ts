export type ShareTone = 'halal' | 'warn' | 'expired' | 'revoked';
export type ShareData = {
  tone: ShareTone;
  title: string;
  sub: string;
  lines: { label: string; value: string }[];
  date: string; // dd.mm.yyyy — карточка жасалған күн
};
let current: ShareData | null = null;
export const shareStore = { get: () => current, set: (v: ShareData | null) => { current = v; } };
