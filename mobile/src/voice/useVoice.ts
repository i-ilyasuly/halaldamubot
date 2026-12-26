import { useRef, useState } from 'react';
import { ExpoSpeechRecognitionModule, useSpeechRecognitionEvent } from 'expo-speech-recognition';
import { useSharedValue, withTiming } from 'react-native-reanimated';
import { getLang } from '../i18n';

// Телефонның дауыс тану қызметі: айтылған сөз жазу жолағына түседі (жіберу — пайдаланушының қолында).
export function useVoice(onText: (text: string) => void, onFail: () => void) {
  const [listening, setListening] = useState(false);
  const active = useRef(false);
  const level = useSharedValue(0);
  // Мән −2…10 аралығында келеді; 0-ден төмені естілмейді.
  useSpeechRecognitionEvent('volumechange', (e) => { level.set(withTiming(Math.min(1, Math.max(0, e.value / 8)), { duration: 90 })); });
  useSpeechRecognitionEvent('result', (e) => { if (active.current) onText(e.results[0]?.transcript ?? ''); });
  useSpeechRecognitionEvent('end', () => { active.current = false; setListening(false); });
  useSpeechRecognitionEvent('error', (e) => {
    const real = e.error !== 'no-speech' && e.error !== 'aborted';
    active.current = false;
    setListening(false);
    if (real) onFail();
  });
  const toggle = async () => {
    try {
      if (active.current) { ExpoSpeechRecognitionModule.stop(); return; }
      const perm = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      if (!perm.granted) { onFail(); return; }
      active.current = true;
      setListening(true);
      ExpoSpeechRecognitionModule.start({ lang: getLang() === 'ru' ? 'ru-RU' : 'kk-KZ', interimResults: true, continuous: false, volumeChangeEventOptions: { enabled: true, intervalMillis: 90 } });
    } catch {
      active.current = false;
      setListening(false);
      onFail();
    }
  };
  const cancel = () => { if (active.current) { active.current = false; setListening(false); try { ExpoSpeechRecognitionModule.abort(); } catch { /* бітіп қалған */ } } };
  return { listening, level, toggle, cancel };
}
