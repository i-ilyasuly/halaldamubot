import { useEffect, useState } from 'react';
import { Keyboard, Platform } from 'react-native';

// Пернетақта көрінгенде: төменгі табтар жасырылады, жазу блогы пернетақтадан 12px жоғары тұрады (Figma).
export function useKeyboardVisible(): boolean {
  const [v, setV] = useState(false);
  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow', () => setV(true));
    const hide = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide', () => setV(false));
    return () => { show.remove(); hide.remove(); };
  }, []);
  // Вебте (Figma-мен салыстыру): ?kb=1 пернетақтаны «көрінді» деп есептейді.
  if (Platform.OS === 'web' && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('kb') === '1') return true;
  return v;
}
