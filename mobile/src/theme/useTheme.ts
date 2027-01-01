import { useColorScheme, Platform } from 'react-native';
import { getColors, Colors, ColorScheme, AccentId } from './tokens';
import { isAccentId, resolveAccent } from './palette';
import { usePrefs } from '../prefs';

// Вебте тексеру үшін: ?theme=dark / ?theme=light және ?accent=blue параметрлері тақырыпты ауыстырады.
function webOverride(): ColorScheme | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const t = new URLSearchParams(window.location.search).get('theme');
  return t === 'dark' || t === 'light' ? t : null;
}

function webAccentOverride(): AccentId | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const a = new URLSearchParams(window.location.search).get('accent');
  return isAccentId(a) ? resolveAccent(a) : null;
}

export function useTheme(): { scheme: ColorScheme; accent: AccentId; c: Colors } {
  const sys = useColorScheme();
  const { theme, accent: prefAccent } = usePrefs();
  const chosen = theme === 'system' ? (sys === 'dark' ? 'dark' : 'light') : theme;
  const scheme: ColorScheme = webOverride() ?? chosen;
  const accent: AccentId = webAccentOverride() ?? resolveAccent(prefAccent);
  return { scheme, accent, c: getColors(scheme, accent) };
}
