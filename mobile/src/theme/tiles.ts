import { colors } from './tokens';

// Боялған белгілердің түстері — Halal Sage & Emerald жүйесімен біріздендірілген.
export type Tint = 'red' | 'orange' | 'amber' | 'green' | 'teal' | 'blue' | 'violet' | 'pink' | 'slate';
export type TileTint = Tint | 'accent';

/** Түнде өңі ашығырақ: қою sage фонда да анық көрінуі керек. */
export const TINTS: Record<'light' | 'dark', Record<Tint, string>> = {
  light: {
    red: colors.light.haramIcon,
    orange: colors.light.expiredIcon,
    amber: colors.light.warnIcon,
    green: colors.light.brandPrimary,
    teal: '#0e8f9c',
    blue: colors.light.blue,
    violet: '#7054d6',
    pink: '#c83e93',
    slate: colors.light.textTertiary,
  },
  dark: {
    red: colors.dark.haramIcon,
    orange: colors.dark.expiredIcon,
    amber: colors.dark.warnIcon,
    green: colors.dark.halalIcon,
    teal: '#56c7d2',
    blue: colors.dark.blue,
    violet: '#a996ff',
    pink: '#f086c4',
    slate: colors.dark.textTertiary,
  },
};
/** Белгінің фоны: сол түстің өзі, 11 % (түнде 18 %). */
export const TILE_ALPHA = { light: '1c', dark: '2e' } as const;
