import Constants from 'expo-constants';
import { Platform } from 'react-native';

export type AppPlatform = 'android' | 'ios';

const expo = Constants.expoConfig;

/** Қолданушыға көрінетін нұсқа аты, мысалы «1.0.0». */
export const APP_VERSION: string = expo?.version ?? '1.0.0';

/** Салыстыруға арналған бүтін нұсқа нөмірі (Android versionCode / iOS buildNumber). */
export const APP_BUILD: number = (() => {
  if (Platform.OS === 'ios') {
    const n = Number(expo?.ios?.buildNumber ?? '1');
    return Number.isFinite(n) && n > 0 ? Math.floor(n) : 1;
  }
  const n = Number(expo?.android?.versionCode ?? 1);
  return Number.isFinite(n) && n > 0 ? Math.floor(n) : 1;
})();

export const APP_PLATFORM: AppPlatform = Platform.OS === 'ios' ? 'ios' : 'android';
