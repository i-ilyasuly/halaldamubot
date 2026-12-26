// Көлеңке тек boxShadow арқылы: Android-тың elevation көлеңкесі мөлдірлікке бағынбайды,
// сондықтан мәзір өшкенде кешігіп қалатын (Патша, 2026-12-26).
export const SHADOW = {
  menu: '0px 6px 20px rgba(0,0,0,0.18)',
  bar: '0px 2px 10px rgba(0,0,0,0.10)',
  lift: '0px 3px 10px rgba(0,0,0,0.14)',
  card: '0px 4px 18px rgba(0,0,0,0.16)',
} as const;
