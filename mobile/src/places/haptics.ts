import { haptic } from '../theme/haptics';

/** Бірыңғай тактильді дірілге көпір: ескі `tap(ms)` шақырулары енді expo-haptics арқылы орындалады. */
export function tap(ms = 10): void {
  if (ms >= 15) haptic.medium();
  else haptic.tick();
}

export { haptic };
