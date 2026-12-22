import { useColorScheme, Platform } from 'react-native';
import { colors, Colors, ColorScheme } from './tokens';
import { usePrefs } from '../prefs';

// Вебте тексеру үшін: ?theme=dark / ?theme=light параметрі жүйелік тақырыпты ауыстырады.
function webOverride(): ColorScheme | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const t = new URLSearchParams(window.location.search).get('theme');
  return t === 'dark' || t === 'light' ? t : null;
}

export function useTheme(): { scheme: ColorScheme; c: Colors } {
  const sys = useColorScheme();
  const { theme } = usePrefs();
  const chosen = theme === 'system' ? (sys === 'dark' ? 'dark' : 'light') : theme;
  const scheme: ColorScheme = webOverride() ?? chosen;
  return { scheme, c: colors[scheme] };
}
