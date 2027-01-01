import React, { useRef } from 'react';
import { Pressable, Text, View } from 'react-native';
import Animated, { cancelAnimation, Easing, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { haptic } from '../theme/haptics';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { Icon, IconName } from './Icon';

const HOLD_MS = 1600;

/** Қауіпті әрекет: түйме қызылға толғанша басып тұру керек; ерте жіберсе — кері қайтады. */
export function HoldButton({ label, hint, icon, onDone }: { label: string; hint: string; icon: IconName; onDone: () => void }) {
  const { c } = useTheme();
  const fill = useSharedValue(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [holding, setHolding] = React.useState(false);
  const start = () => {
    setHolding(true);
    haptic.tick();
    fill.set(withTiming(1, { duration: HOLD_MS, easing: Easing.linear }));
    timer.current = setTimeout(() => { timer.current = null; haptic.warning(); onDone(); stop(); }, HOLD_MS);
  };
  const stop = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    setHolding(false);
    cancelAnimation(fill);
    fill.set(withTiming(0, { duration: 260, easing: Easing.out(Easing.quad) }));
  };
  React.useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const bar = useAnimatedStyle(() => ({ width: `${fill.get() * 100}%` }));
  const content = (color: string) => (
    <View style={{ position: 'absolute', inset: 0, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10 }}>
      <Icon name={icon} color={color} size={18} />
      <Text numberOfLines={1} style={{ ...type.heading, color }}>{holding ? hint : label}</Text>
    </View>
  );
  const [w, setW] = React.useState(0);
  return (
    <Pressable onPressIn={start} onPressOut={stop} accessibilityRole="button" accessibilityLabel={label} accessibilityHint={hint}
      onAccessibilityTap={onDone} onLayout={(e) => setW(e.nativeEvent.layout.width)}
      style={{ height: 52, borderRadius: 14, overflow: 'hidden', backgroundColor: c.bgSurface }}>
      {content(c.feedbackNegative)}
      {/* Қызыл толтыру: үстіндегі жазу сонымен бірге аққа ауысады. */}
      <Animated.View style={[{ position: 'absolute', left: 0, top: 0, bottom: 0, overflow: 'hidden', backgroundColor: c.haramSolid }, bar]}>
        <View style={{ width: w, height: 52 }}>{content(c.haramSolidFg)}</View>
      </Animated.View>
    </Pressable>
  );
}
