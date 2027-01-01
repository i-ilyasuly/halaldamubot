import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
} from 'expo-audio';
import type { RecordingOptions } from 'expo-audio';
import { useSharedValue, withTiming } from 'react-native-reanimated';
import { haptic } from '../theme/haptics';

export type VoiceClip = {
  uri: string;
  durationMs: number;
  mime: string;
  peaks: number[];
};

export type VoiceFailReason = 'permission' | 'too_short' | 'unsupported' | 'failed';

const MIN_RECORD_MS = 500;
const MAX_RECORD_MS = 120_000;
const LIVE_BARS = 24;
const POLL_MS = 85;

// Моно AAC (.m4a) — дауысқа сапалы әрі жеңіл (~8 КБ/с), `document` бумасында тарихпен бірге сақталады.
const VOICE_OPTIONS: RecordingOptions = {
  ...RecordingPresets.HIGH_QUALITY,
  directory: 'document',
  isMeteringEnabled: true,
  numberOfChannels: 1,
  bitRate: 64000,
  sampleRate: 44100,
};

/** dBFS (−60…0) өлшемін 0.12…1.0 аралығына жұмсақ келтіру. */
function normDb(db?: number): number {
  if (typeof db !== 'number' || !Number.isFinite(db)) return 0.18;
  const clamped = Math.max(-55, Math.min(-4, db));
  const linear = (clamped + 55) / 51;
  return Math.max(0.12, Math.min(1, Math.pow(linear, 1.15)));
}

/** Барлық жазылған деңгейлерді көпіршік толқынына арналған 24 бағанға ықшамдау. */
function downsamplePeaks(all: number[], count = LIVE_BARS): number[] {
  if (!all.length) {
    return Array.from({ length: count }, (_, i) => 0.25 + 0.35 * Math.abs(Math.sin(i * 0.65)));
  }
  const out: number[] = [];
  for (let i = 0; i < count; i++) {
    const start = Math.floor((i * all.length) / count);
    const end = Math.max(start + 1, Math.floor(((i + 1) * all.length) / count));
    let peak = 0;
    for (let j = start; j < end && j < all.length; j++) {
      if (all[j] > peak) peak = all[j];
    }
    out.push(Number(Math.max(0.15, Math.min(1, peak)).toFixed(2)));
  }
  return out;
}

export function formatDuration(ms: number): string {
  const sec = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${s < 10 ? '0' : ''}${s}`;
}

export function useVoice(
  onReady: (clip: VoiceClip) => void,
  onFail: (reason: VoiceFailReason, canAskAgain?: boolean) => void,
) {
  const recorder = useAudioRecorder(VOICE_OPTIONS);
  const [recording, setRecording] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [samples, setSamples] = useState<number[]>(() => Array(LIVE_BARS).fill(0.14));

  const activeRef = useRef(false);
  const startedAtRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const allLevelsRef = useRef<number[]>([]);
  const onReadyRef = useRef(onReady);
  const onFailRef = useRef(onFail);
  onReadyRef.current = onReady;
  onFailRef.current = onFail;

  const level = useSharedValue(0);

  const clearTimer = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const restorePlaybackMode = useCallback(async () => {
    try {
      await setAudioModeAsync({
        allowsRecording: false,
        playsInSilentMode: true,
        shouldRouteThroughEarpiece: false,
      });
    } catch {
      /* еленбейді */
    }
  }, []);

  const cancel = useCallback(async () => {
    clearTimer();
    if (!activeRef.current) return;
    activeRef.current = false;
    setRecording(false);
    setElapsedMs(0);
    setSamples(Array(LIVE_BARS).fill(0.14));
    level.set(withTiming(0, { duration: 120 }));
    haptic.warning();
    try {
      await recorder.stop();
    } catch {
      /* әлдеқашан тоқтаған */
    }
    await restorePlaybackMode();
  }, [clearTimer, level, recorder, restorePlaybackMode]);

  const finish = useCallback(async () => {
    clearTimer();
    if (!activeRef.current) return;
    activeRef.current = false;
    const elapsed = Math.max(0, Date.now() - startedAtRef.current);
    setRecording(false);
    level.set(withTiming(0, { duration: 120 }));
    try {
      await recorder.stop();
    } catch {
      await restorePlaybackMode();
      setElapsedMs(0);
      haptic.warning();
      onFailRef.current('failed');
      return;
    }
    await restorePlaybackMode();

    const status = recorder.getStatus();
    const durationMs = Math.max(elapsed, status.durationMillis || 0);
    const uri = recorder.uri || status.url;
    const peaks = downsamplePeaks(allLevelsRef.current, LIVE_BARS);

    setElapsedMs(0);
    setSamples(Array(LIVE_BARS).fill(0.14));
    allLevelsRef.current = [];

    if (durationMs < MIN_RECORD_MS) {
      haptic.warning();
      onFailRef.current('too_short');
      return;
    }
    if (!uri) {
      haptic.warning();
      onFailRef.current('failed');
      return;
    }
    haptic.soft();
    const mime = Platform.OS === 'web' ? 'audio/webm' : 'audio/mp4';
    onReadyRef.current({ uri, durationMs, mime, peaks });
  }, [clearTimer, level, recorder, restorePlaybackMode]);

  const start = useCallback(async () => {
    if (activeRef.current) return;
    if (Platform.OS === 'web') {
      onFailRef.current('unsupported');
      return;
    }
    try {
      const perm = await requestRecordingPermissionsAsync();
      if (!perm.granted) {
        onFailRef.current('permission', perm.canAskAgain);
        return;
      }
      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true,
        shouldRouteThroughEarpiece: false,
      });
      await recorder.prepareToRecordAsync(VOICE_OPTIONS);
      recorder.record();

      activeRef.current = true;
      startedAtRef.current = Date.now();
      allLevelsRef.current = [];
      setElapsedMs(0);
      setSamples(Array(LIVE_BARS).fill(0.14));
      setRecording(true);
      haptic.medium();

      clearTimer();
      timerRef.current = setInterval(() => {
        if (!activeRef.current) return;
        const nowElapsed = Date.now() - startedAtRef.current;
        setElapsedMs(nowElapsed);
        let lv = 0.2;
        try {
          const st = recorder.getStatus();
          lv = normDb(st.metering);
        } catch {
          lv = 0.2;
        }
        level.set(withTiming(lv, { duration: POLL_MS }));
        allLevelsRef.current.push(lv);
        setSamples((prev) => [...prev.slice(1), lv]);

        if (nowElapsed >= MAX_RECORD_MS) {
          void finish();
        }
      }, POLL_MS);
    } catch {
      clearTimer();
      activeRef.current = false;
      setRecording(false);
      await restorePlaybackMode();
      onFailRef.current('failed');
    }
  }, [clearTimer, finish, level, recorder, restorePlaybackMode]);

  const toggle = useCallback(() => {
    if (activeRef.current) {
      void finish();
    } else {
      void start();
    }
  }, [finish, start]);

  // Қосымша фонға кетсе немесе экран жабылса — микрофонды міндетті түрде өшіру.
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      if (state !== 'active' && activeRef.current) {
        void cancel();
      }
    });
    return () => {
      sub.remove();
      clearTimer();
      if (activeRef.current) {
        activeRef.current = false;
        try {
          void recorder.stop();
        } catch {
          /* еленбейді */
        }
      }
    };
  }, [cancel, clearTimer, recorder]);

  return {
    recording,
    listening: recording,
    elapsedMs,
    samples,
    level,
    start,
    finish,
    cancel,
    toggle,
  };
}
