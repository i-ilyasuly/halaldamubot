// Боялған белгілердің түстері (Патша, 2026-12-26; иконкалары Iconsax, 2026-12-28).
export type Tint = 'red' | 'orange' | 'amber' | 'green' | 'teal' | 'blue' | 'violet' | 'pink' | 'slate';

/** Түнде өңі ашығырақ: қара фонда да анық көрінуі керек. */
export const TINTS: Record<'light' | 'dark', Record<Tint, string>> = {
  light: { red: '#e5484d', orange: '#e8590c', amber: '#b87a00', green: '#2b9a5b', teal: '#0e9aa7', blue: '#2f6fed', violet: '#7c5ce0', pink: '#d6409f', slate: '#64748b' },
  dark: { red: '#ff8a8d', orange: '#ff9d66', amber: '#f2c24b', green: '#6fd89b', teal: '#5fd0da', blue: '#86adff', violet: '#b3a0ff', pink: '#f58ccb', slate: '#a9b6c6' },
};
/** Белгінің фоны: сол түстің өзі, 11 % (түнде 18 %). */
export const TILE_ALPHA = { light: '1c', dark: '2e' } as const;
