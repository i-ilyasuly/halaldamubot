import type { StatusKind } from './glyphs';
import { colors, type ColorScheme } from './tokens';

type Look = { bg: string; icon: string; fg: string };
const look = (bg: string, icon: string, fg: string): Look => ({ bg, icon, fg });

/**
 * ҚМДБ мәртебелерінің бірыңғай палитрасы — тікелей tokens.ts («Halal Sage & Emerald») мәндерінен алынады.
 * Барлық мәтін-фон жұптары WCAG AA (≥ 4.5:1) контраст талабына сай.
 */
const build = (c: (typeof colors)[ColorScheme]): Record<StatusKind, Look> => ({
  active:  look(c.halalBg,   c.halalIcon,   c.halalFg),
  expired: look(c.expiredBg, c.expiredIcon, c.expiredFg),
  stopped: look(c.haramBg,   c.haramIcon,   c.haramFg),
  soon:    look(c.warnBg,    c.warnIcon,    c.warnFg),
  none:    look(c.unknownBg, c.textTertiary, c.unknownFg),
  allowed: look(c.halalBg,   c.halalIcon,   c.halalFg),
  doubt:   look(c.expiredBg, c.expiredIcon, c.expiredFg),
  haram:   look(c.haramBg,   c.haramIcon,   c.haramFg),
});

export const STATUS: Record<ColorScheme, Record<StatusKind, Look>> = {
  light: build(colors.light),
  dark: build(colors.dark),
};
