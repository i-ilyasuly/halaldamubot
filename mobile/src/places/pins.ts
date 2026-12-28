import type { StatusKind } from '../theme/glyphs';
import type { ColorScheme } from '../theme/tokens';

// Картада әр мекеме өз мәртебесінің иконкасымен тұрады (Патша, 2026-12-28). Суреттері дайын: tools/icons/pins.py.
type Pin = { image: number; on: number; z: number };
const PINS: Record<ColorScheme, Partial<Record<StatusKind, Pin>> & { active: Pin }> = {
  light: {
    active: { image: require('../../assets/map/pin-active-light.png'), on: require('../../assets/map/pin-active-light-on.png'), z: 5 },
    soon: { image: require('../../assets/map/pin-soon-light.png'), on: require('../../assets/map/pin-soon-light-on.png'), z: 4 },
    expired: { image: require('../../assets/map/pin-expired-light.png'), on: require('../../assets/map/pin-expired-light-on.png'), z: 3 },
    stopped: { image: require('../../assets/map/pin-stopped-light.png'), on: require('../../assets/map/pin-stopped-light-on.png'), z: 2 },
  },
  dark: {
    active: { image: require('../../assets/map/pin-active-dark.png'), on: require('../../assets/map/pin-active-dark-on.png'), z: 5 },
    soon: { image: require('../../assets/map/pin-soon-dark.png'), on: require('../../assets/map/pin-soon-dark-on.png'), z: 4 },
    expired: { image: require('../../assets/map/pin-expired-dark.png'), on: require('../../assets/map/pin-expired-dark-on.png'), z: 3 },
    stopped: { image: require('../../assets/map/pin-stopped-dark.png'), on: require('../../assets/map/pin-stopped-dark-on.png'), z: 2 },
  },
};
export const ME = require('../../assets/map/me.png');

export const pinOf = (scheme: ColorScheme, kind: StatusKind): Pin => PINS[scheme][kind] ?? PINS[scheme].active;
