import React, { useCallback, useState } from 'react';
import { Pressable, ScrollView, Text, useColorScheme, useWindowDimensions, View } from 'react-native';
import { useIsFocused } from 'expo-router';
import Animated, { Easing, useAnimatedStyle, useReducedMotion, useSharedValue, withTiming } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { TrySize } from '../src/chat/textSize';
import { t } from '../src/i18n';
import { Sample } from '../src/look/Sample';
import { SizeSlider } from '../src/look/SizeSlider';
import { ThemeSwitch } from '../src/look/ThemeSwitch';
import { Prefs, prefsStore, usePrefs } from '../src/prefs';
import { ProfileTopBar, Toggle } from '../src/profile/ProfileParts';
import { colors } from '../src/theme/tokens';
import { type } from '../src/theme/type';
import { useTheme } from '../src/theme/useTheme';

/** Көрініс: жоғарыда тірі үлгі, астында түсі, чаттағы мәтіннің өлшемі мен қар (Патша, 2026-12-29, 3-нұсқа). */
export default function Look() {
  const { c, scheme } = useTheme();
  const system = useColorScheme() === 'dark' ? 'dark' : 'light';
  const prefs = usePrefs();
  const still = useReducedMotion();
  const focused = useIsFocused();
  const { width, height } = useWindowDimensions();
  const [size, setSize] = useState<number | null>(null); // сүйреп жатқандағы өлшем, әлі сақталмаған
  const snow = prefs.snow ?? !still;

  // Жаңа түс басылған жерден дөңгелектеніп жайылады, сосын бет соған ауысады.
  const [wave, setWave] = useState<{ x: number; y: number; r: number; color: string; theme: Prefs['theme'] } | null>(null);
  const grow = useSharedValue(0), fade = useSharedValue(1);
  const clear = useCallback(() => setWave(null), []);
  const settle = useCallback((theme: Prefs['theme']) => {
    prefsStore.set({ theme });
    fade.set(withTiming(0, { duration: 220 }, (done) => { 'worklet'; if (done) scheduleOnRN(clear); }));
  }, [clear, fade]);
  const pick = (theme: Prefs['theme'], at: { x: number; y: number }) => {
    if (wave || theme === prefs.theme) return;
    const next = theme === 'system' ? system : theme;
    if (still || next === scheme) { prefsStore.set({ theme }); return; }
    setWave({ ...at, r: Math.hypot(Math.max(at.x, width - at.x), Math.max(at.y, height - at.y)) + 40, color: colors[next].bgBase, theme });
    grow.set(0); fade.set(1);
    grow.set(withTiming(1, { duration: 340, easing: Easing.inOut(Easing.quad) }, (done) => { 'worklet'; if (done) scheduleOnRN(settle, theme); }));
  };
  const circle = useAnimatedStyle(() => ({ opacity: fade.get(), transform: [{ scale: grow.get() }] }));

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('prof.theme')} />
      <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 12, paddingBottom: 40, gap: 20 }}>
        <TrySize.Provider value={size}><Sample snow={snow} run={focused} /></TrySize.Provider>
        <View style={{ gap: 8 }}>
          <ThemeSwitch value={wave?.theme ?? prefs.theme} onPick={pick} />
          <Text style={{ ...type.label, color: c.textSecondary, textAlign: 'center' }}>{t(`look.${wave?.theme ?? prefs.theme}` as const)}</Text>
        </View>
        <SizeSlider value={size ?? prefs.textSize} onTry={setSize} onDone={(textSize) => { prefsStore.set({ textSize }); setSize(null); }} />
        <Pressable onPress={() => prefsStore.set({ snow: !snow })} accessibilityRole="switch" accessibilityState={{ checked: snow }}
          style={{ minHeight: 44, flexDirection: 'row', alignItems: 'center' }}>
          <Text style={{ flex: 1, ...type.body, color: c.textPrimary }}>{t('look.snow')}</Text>
          <Toggle on={snow} />
        </Pressable>
      </ScrollView>
      {wave ? <Animated.View pointerEvents="none" style={[{ position: 'absolute', left: wave.x - wave.r, top: wave.y - wave.r, width: 2 * wave.r, height: 2 * wave.r, borderRadius: wave.r, backgroundColor: wave.color }, circle]} /> : null}
    </View>
  );
}
