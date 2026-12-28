import type { StatusKind } from './glyphs';
import type { ColorScheme } from './tokens';

type Look = { bg: string; icon: string; fg: string };
const look = (bg: string, icon: string, fg: string): Look => ({ bg, icon, fg });

/**
 * Мәртебелердің түстері. expired, stopped — halaldamu.kz-тегінің дәл өзі, тек жазуы қоюырақ: сайттың түсі телефондағы
 * ұсақ әріпке тым ашық (қарсылығы 2,3–3,4; кемі 4,5 керек). Қалғандары сол үлгімен қосылды. active сайтта көк, бізде
 * жасыл (Патша, 2026-12-28); сайттағы көк енді tokens.ts ішіндегі blue* түстерінде: чат хабарламасы мен карта түймесі.
 */
export const STATUS: Record<ColorScheme, Record<StatusKind, Look>> = {
  light: {
    active: look('#ddf3e2', '#44ac36', '#1f7a3e'), expired: look('#ffead2', '#dc8d37', '#9c590c'), stopped: look('#ffe3df', '#cd5555', '#b53a3a'),
    soon: look('#fff3c7', '#d29b00', '#765600'), none: look('#ececef', '#8a8a93', '#5c5c63'),
    allowed: look('#ddf3e2', '#44ac36', '#1f7a3e'), doubt: look('#ffead2', '#dc8d37', '#9c590c'), haram: look('#ffe3df', '#cd5555', '#b53a3a'),
  },
  dark: {
    active: look('#16321f', '#5cc46f', '#8fe0a6'), expired: look('#3a2a14', '#e8a04e', '#f3bc7c'), stopped: look('#3d1e1c', '#e8807a', '#f5a7a1'),
    soon: look('#3a3110', '#e5bc3a', '#f2d06b'), none: look('#2a302d', '#8e9491', '#c9cecb'),
    allowed: look('#16321f', '#5cc46f', '#8fe0a6'), doubt: look('#3a2a14', '#e8a04e', '#f3bc7c'), haram: look('#3d1e1c', '#e8807a', '#f5a7a1'),
  },
};
