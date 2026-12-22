import AsyncStorage from '@react-native-async-storage/async-storage';
import { uid } from './store';

// Кездейсоқ орнату нөмірі: серверде күндік шекті санау үшін ғана (жеке дерек емес).
let cached: Promise<string> | null = null;
export function installId(): Promise<string> {
  cached ??= AsyncStorage.getItem('install.v1')
    .then(async (v) => {
      if (v) return v;
      const n = uid() + uid();
      await AsyncStorage.setItem('install.v1', n);
      return n;
    })
    .catch(() => 'unknown');
  return cached;
}
