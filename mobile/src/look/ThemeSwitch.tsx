import React, { useEffect, useState } from 'react';
import { GestureResponderEvent, Pressable, Text, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { t } from '../i18n';
import type { Prefs } from '../prefs';
import { EASE } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';

const LIST = [['light', 'prof.light'], ['system', 'prof.themeVal'], ['dark', 'prof.dark']] as const;
const INSET = 4, HIGH = 40;

/** Үш түстің ауыстырғышы: ақ таблетка таңдалғанына сырғып барады. onPick — басылған жерімен бірге: жаңа түс содан жайылады. */
export function ThemeSwitch({ value, onPick }: { value: Prefs['theme']; onPick: (v: Prefs['theme'], at: { x: number; y: number }) => void }) {
  const { c, scheme } = useTheme();
  const [w, setW] = useState(0);
  const cell = Math.max(0, (w - 2 * INSET) / LIST.length), i = LIST.findIndex(([k]) => k === value);
  const x = useSharedValue(-1);
  useEffect(() => { if (cell) x.set(x.get() < 0 ? i * cell : withTiming(i * cell, { duration: 220, easing: EASE })); }, [cell, i, x]);
  const pill = useAnimatedStyle(() => ({ transform: [{ translateX: Math.max(0, x.get()) }] }));
  return (
    <View accessibilityRole="radiogroup" onLayout={(e) => setW(e.nativeEvent.layout.width)} style={{ height: HIGH + 2 * INSET, borderRadius: HIGH / 2 + INSET, backgroundColor: c.bgSurface, padding: INSET, flexDirection: 'row' }}>
      <Animated.View style={[{ position: 'absolute', left: INSET, top: INSET, width: cell, height: HIGH, borderRadius: HIGH / 2, backgroundColor: scheme === 'dark' ? c.bgSurface2 : c.bgBase, boxShadow: SHADOW.lift }, pill]} />
      {LIST.map(([k, label]) => (
        <Pressable key={k} accessibilityRole="radio" accessibilityState={{ selected: k === value }} onPress={(e: GestureResponderEvent) => onPick(k, { x: e.nativeEvent.pageX, y: e.nativeEvent.pageY })}
          style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
          <Text numberOfLines={1} style={{ ...(k === value ? type.bodyStrong : type.body), color: k === value ? c.textPrimary : c.textSecondary }}>{t(label)}</Text>
        </Pressable>
      ))}
    </View>
  );
}
