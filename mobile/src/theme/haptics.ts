import { AppState, Platform } from 'react-native';
import * as Haptics from 'expo-haptics';
import { prefsStore } from '../prefs';

const TAP_GAP_MS = 45;
const STREAM_GAP_MS = 155;

let lastTapAt = 0;
let lastStreamAt = 0;

function enabled(): boolean {
  if (Platform.OS === 'web') return false;
  return prefsStore.get().haptics !== false;
}

function safe(fn: () => Promise<void>): void {
  try {
    void fn().catch(() => {});
  } catch {
    /* веб не қолдамайтын құрылғыда үнсіз өткіземіз */
  }
}

/**
 * Қосымшаның бірыңғай тактильді діріл жүйесі (expo-haptics: iOS Taptic Engine + Android LRA).
 * Профильдегі «Діріл» баптауына бағынады және қабаттасқан қос дірілден қорғайды (throttle).
 */
export const haptic = {
  /** Өте нәзік «тық» (Selection): таб ауыстыру, акцент/қала/сүзгі, чиптер, карусель, бренд сілтемесі, zoom. */
  tick(): void {
    if (!enabled()) return;
    const now = Date.now();
    if (now - lastTapAt < TAP_GAP_MS) return;
    lastTapAt = now;
    safe(() => Haptics.selectionAsync());
  },

  /** Жұмсақ түрту (Impact.Soft): хабарлама жіберу, лайк/сақтау, тема ауыстыру, дауыс ойнату/жіберу, суретке түсіру. */
  soft(): void {
    if (!enabled()) return;
    const now = Date.now();
    if (now - lastTapAt < TAP_GAP_MS) return;
    lastTapAt = now;
    safe(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Soft));
  },

  /** Айқын механикалық басу (Impact.Medium): ұзақ басу мәзірі, дауыс жазуды бастау, жауапты тоқтату, кластер. */
  medium(): void {
    if (!enabled()) return;
    lastTapAt = Date.now();
    safe(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium));
  },

  /** Оң қос ырғақ (Notification.Success): Халал ✅ расталды, көшіру сәтті, база жаңарды, өтінім жіберілді. */
  success(): void {
    if (!enabled()) return;
    lastTapAt = Date.now();
    safe(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success));
  },

  /** Ескерту ырғағы (Notification.Warning): күмәнді/мерзімі өткен/базада жоқ ⚠️, дауысты жою, шек, HoldButton. */
  warning(): void {
    if (!enabled()) return;
    lastTapAt = Date.now();
    safe(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning));
  },

  /** Айқын тоқтату (Notification.Error): харам/тоқтатылған/жалған белгі ❌, желі қатесі. */
  error(): void {
    if (!enabled()) return;
    lastTapAt = Date.now();
    safe(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error));
  },

  /** ChatGPT/Claude стиліндегі ағынды жауап микро-дірілі (~155 мс аралық, тек экран белсенді кезде). */
  streamTick(): void {
    if (!enabled()) return;
    if (AppState.currentState !== 'active') return;
    const now = Date.now();
    if (now - lastStreamAt < STREAM_GAP_MS) return;
    lastStreamAt = now;
    safe(() => Haptics.selectionAsync());
  },

  /** Сканер нәтижесінің тонына сай семантикалық діріл (көзбен қарамай-ақ қолмен сезу үшін). */
  forScanTone(tone: 'halal' | 'haram' | 'soon' | 'missing' | 'searching' | string): void {
    if (tone === 'halal') {
      haptic.success();
    } else if (tone === 'haram') {
      haptic.error();
    } else if (tone === 'soon' || tone === 'missing') {
      haptic.warning();
    } else {
      haptic.soft();
    }
  },
};
