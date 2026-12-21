import { Platform } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

// Вебте (тек Figma-мен салыстыру үшін): ?inset=48 жоғарғы inset-ті қолмен береді.
export function useTopInset(): number {
  const insets = useSafeAreaInsets();
  if (Platform.OS === 'web' && typeof window !== 'undefined') {
    const v = new URLSearchParams(window.location.search).get('inset');
    if (v !== null) return Number(v);
  }
  return insets.top;
}
