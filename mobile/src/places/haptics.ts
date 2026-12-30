import { Platform, Vibration } from 'react-native';

/** Жеңіл тактильді діріл: белгіні басқанда, санат ауыстырғанда не карточканы сырғытқанда. */
export function tap(ms = 10): void {
  if (Platform.OS === 'web') return;
  try { Vibration.vibrate(ms); } catch {}
}
