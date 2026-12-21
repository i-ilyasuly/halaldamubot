import { useColorScheme, Platform } from 'react-native';
import { colors, Colors, ColorScheme } from './tokens';

// Вебте тексеру үшін: ?theme=dark / ?theme=light параметрі жүйелік тақырыпты ауыстырады.
function webOverride(): ColorScheme | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const t = new URLSearchParams(window.location.search).get('theme');
  return t === 'dark' || t === 'light' ? t : null;
}

export function useTheme(): { scheme: ColorScheme; c: Colors } {
  const sys = useColorScheme();
  const scheme: ColorScheme = webOverride() ?? (sys === 'dark' ? 'dark' : 'light');
  return { scheme, c: colors[scheme] };
}
