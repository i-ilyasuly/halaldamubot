import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, AppVersionPayload, setUpdateRequiredHandler } from '../api/client';
import { prefsStore } from '../prefs';
import { APP_BUILD, APP_PLATFORM, APP_VERSION } from './version';

export type DismissRecord = { build: number; at: number };

export type UpdateState = {
  ready: boolean;
  checking: boolean;
  visible: boolean;
  offlineError: boolean;
  info: AppVersionPayload | null;
};

const CACHE_KEY = 'update.gate.v1';
const DISMISS_KEY = 'update.dismissed.v1';
const CHECK_INTERVAL_MS = 15 * 60 * 1000;
const SOFT_SNOOZE_MS = 24 * 60 * 60 * 1000;

/** Таза шешім функциясы (юнит-тест үшін бөлек шығарылды). */
export function shouldShowUpdate(
  payload: AppVersionPayload | null,
  currentBuild: number,
  dismissed: DismissRecord | null,
  nowMs: number,
): boolean {
  if (!payload) return false;
  if (payload.mode === 'force') {
    return payload.min_build > 0 ? currentBuild < payload.min_build : true;
  }
  if (payload.mode === 'soft') {
    if (payload.latest_build > 0 && currentBuild >= payload.latest_build) return false;
    if (dismissed && dismissed.build === payload.latest_build && nowMs - dismissed.at < SOFT_SNOOZE_MS) {
      return false;
    }
    return true;
  }
  return false;
}

let state: UpdateState = { ready: false, checking: false, visible: false, offlineError: false, info: null };
let dismissed: DismissRecord | null = null;
let lastCheckedAt = 0;
let lastCheckedLang: string | null = null;
let initPromise: Promise<void> | null = null;
let inflight: Promise<void> | null = null;
const subs = new Set<() => void>();

function emit(patch: Partial<UpdateState>) {
  state = { ...state, ...patch };
  subs.forEach((f) => f());
}

async function loadCache() {
  initPromise ??= (async () => {
    try {
      const [rawInfo, rawDismiss] = await Promise.all([
        AsyncStorage.getItem(CACHE_KEY),
        AsyncStorage.getItem(DISMISS_KEY),
      ]);
      if (rawDismiss) {
        const parsed = JSON.parse(rawDismiss) as DismissRecord;
        if (parsed && typeof parsed.build === 'number' && typeof parsed.at === 'number') {
          dismissed = parsed;
        }
      }
      if (rawInfo) {
        const cached = JSON.parse(rawInfo) as AppVersionPayload;
        // Пайдаланушы жаңартып үлгерсе, ескі бұғаттау кэшін бірден тазалаймыз.
        if (cached && cached.mode === 'force' && cached.min_build > 0 && APP_BUILD >= cached.min_build) {
          await AsyncStorage.removeItem(CACHE_KEY).catch(() => {});
        } else if (cached && shouldShowUpdate(cached, APP_BUILD, dismissed, Date.now())) {
          emit({ info: cached, visible: true });
        }
      }
    } catch {
      // Бүлінген кэш қосымшаны бұзбауы тиіс.
    } finally {
      emit({ ready: true });
    }
  })();
  return initPromise;
}

async function check(force = false): Promise<void> {
  await loadCache();
  await prefsStore.ready().catch(() => {});
  const lang = prefsStore.get().lang === 'ru' ? 'ru' : 'kz';
  const now = Date.now();
  if (!force && lastCheckedLang === lang && now - lastCheckedAt < CHECK_INTERVAL_MS) {
    return;
  }
  if (inflight) return inflight;

  emit({ checking: true });
  inflight = (async () => {
    try {
      const payload = await api.appVersion(APP_PLATFORM, APP_BUILD, APP_VERSION, lang);
      lastCheckedAt = Date.now();
      lastCheckedLang = lang;
      if (payload.mode === 'ok') {
        await AsyncStorage.removeItem(CACHE_KEY).catch(() => {});
        emit({ info: payload, visible: false, offlineError: false, checking: false });
        return;
      }
      await AsyncStorage.setItem(CACHE_KEY, JSON.stringify(payload)).catch(() => {});
      const show = shouldShowUpdate(payload, APP_BUILD, dismissed, Date.now());
      emit({ info: payload, visible: show, offlineError: false, checking: false });
    } catch {
      // Желі жоқ не сервер жауап бермеді: бұрын кэштелген міндетті бұғат болса, интернетсіз баннер көрсетеміз.
      emit({ checking: false, offlineError: state.visible });
    } finally {
      inflight = null;
    }
  })();
  return inflight;
}

function dismiss() {
  if (!state.info || state.info.mode !== 'soft') return;
  dismissed = { build: state.info.latest_build, at: Date.now() };
  AsyncStorage.setItem(DISMISS_KEY, JSON.stringify(dismissed)).catch(() => {});
  emit({ visible: false });
}

// Кез келген API 426 update_required қайтарса, жаңарту тексерісін бірден іске қосамыз.
setUpdateRequiredHandler(() => {
  void check(true);
});

export const updateStore = {
  get: () => state,
  ready: loadCache,
  check,
  dismiss,
  subscribe: (f: () => void) => {
    void loadCache();
    subs.add(f);
    return () => { subs.delete(f); };
  },
};

export const useUpdateGate = () => useSyncExternalStore(updateStore.subscribe, updateStore.get, updateStore.get);
