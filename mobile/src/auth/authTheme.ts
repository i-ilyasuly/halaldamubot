import { colors, hexAlpha, type Colors, type ColorScheme } from '../theme/tokens';
import { useTheme } from '../theme/useTheme';

// Кіру экрандарының түстері: таңдалған акцент пен palette.ts → tokens.ts жүйесінен алынады (+ Telegram бренд көгі).
export type AuthTheme = {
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
};

export function authThemeFor(c: Colors, scheme: ColorScheme): AuthTheme {
  const dark = scheme === 'dark';
  return {
    stageTop: c.brandSoft,
    stageMid: c.bgSurface,
    halo: hexAlpha(c.brandPrimary, dark ? 0.14 : 0.12),
    tgBg: c.waterBg,
    tgFg: c.waterFg,
    tgBorder: hexAlpha(c.blue, dark ? 0.28 : 0.30),
    segOn: c.brandPrimary,
    segOff: c.borderDefault,
    greenBtn: c.brandPrimary,
    greenBtnFg: c.textOnBrand,
    greenSoft: c.brandSoft,
    greenFg: c.brandSoftFg,
    greenIcon: c.brandPrimary,
    errSoft: c.haramBg,
    errFg: c.haramFg,
    blueAccent: dark ? '#5bc5f8' : '#2aabee', // Telegram ресми бренд түсі
  };
}

export function useAuthTheme(): AuthTheme {
  const { c, scheme } = useTheme();
  return authThemeFor(c, scheme);
}

export const AUTH_THEME: Record<ColorScheme, AuthTheme> = {
  light: authThemeFor(colors.light, 'light'),
  dark: authThemeFor(colors.dark, 'dark'),
};
