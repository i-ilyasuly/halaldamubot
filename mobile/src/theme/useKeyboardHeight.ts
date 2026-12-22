import { useEffect, useState } from 'react';
import { Keyboard, Platform } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

// Android edge-to-edge режимінде терезе пернетақтаға өзі кішіреймейді: биіктігін өзіміз қосамыз.
export function useKeyboardHeight(): number {
  const [h, setH] = useState(0);
  const { bottom } = useSafeAreaInsets();
  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow', (e) => setH(e.endCoordinates.height));
    const hide = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide', () => setH(0));
    return () => { show.remove(); hide.remove(); };
  }, []);
  // React Native Android-та биіктікті навигация жолағынсыз береді.
  return h ? h + (Platform.OS === 'android' ? bottom : 0) : 0;
}
