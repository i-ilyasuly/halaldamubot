import React from 'react';
import { View } from 'react-native';
import Animated, { interpolateColor, SharedValue, useAnimatedStyle } from 'react-native-reanimated';
import { SHADOW } from '../theme/shadow';
import { useTheme } from '../theme/useTheme';

const STEP = 13, SEEN = 3;
const POOL = [0, 1, 2, 3, 4];

/**
 * Үш нүктелі көрсеткіш (Патша, 2026-12-28). at — карточканың орны, саусақпен бірге жүреді; first — сол жақтағы нүктенің нөмірі.
 * Сырғытқанда белгі келесі нүктеге өтеді; карточка орнына тұрғанда first бірге өсіп, қатар солға жылжиды: сол жақтағысы
 * сөніп, оң жақтан жаңасы шығады. Артқа қайтқанда керісінше.
 */
export function PagerDots({ at, first, count }: { at: SharedValue<number>; first: SharedValue<number>; count: number }) {
  const { c } = useTheme();
  if (count < 2) return null;
  return (
    <View pointerEvents="none" accessible={false} style={{ alignSelf: 'center', height: 18, paddingHorizontal: 5, borderRadius: 9, justifyContent: 'center', backgroundColor: c.bgBase, boxShadow: SHADOW.lift }}>
      <View style={{ width: STEP * Math.min(count, SEEN), height: 18, overflow: 'hidden' }}>
        {POOL.map((j) => <Dot key={j} j={j} at={at} first={first} count={count} off={c.borderStrong} on={c.brandPrimary} />)}
      </View>
    </View>
  );
}

function Dot({ j, at, first, count, off, on }: { j: number; at: SharedValue<number>; first: SharedValue<number>; count: number; off: string; on: string }) {
  const style = useAnimatedStyle(() => {
    const p = at.get(), end = Math.max(0, count - SEEN);
    const from = Math.min(end, Math.max(0, p - SEEN + 1, Math.min(first.get(), p))); // белгі қашан да көрініп тұрады
    const k = Math.floor(from) - 1 + j, slot = k - from;
    const lit = Math.max(0, 1 - Math.abs(k - p));
    const seen = k < 0 || k >= count ? 0 : slot < 0 ? 1 + slot : slot > SEEN - 1 ? SEEN - slot : 1;
    return { opacity: Math.max(0, seen), backgroundColor: interpolateColor(lit, [0, 1], [off, on]), transform: [{ translateX: slot * STEP + (STEP - 8) / 2 }, { scale: 0.72 + 0.28 * lit }] };
  });
  return <Animated.View style={[{ position: 'absolute', left: 0, top: 5, width: 8, height: 8, borderRadius: 4 }, style]} />;
}
