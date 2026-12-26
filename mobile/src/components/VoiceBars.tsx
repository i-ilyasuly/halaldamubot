import React, { useCallback } from 'react';
import { View } from 'react-native';
import Animated, { FrameInfo, SharedValue, useAnimatedStyle, useFrameCallback, useReducedMotion, useSharedValue } from 'react-native-reanimated';

const REST = [4, 10, 16, 8, 4]; // тыныш тұрғандағы биіктіктер, dp
const MAX = 18;

function Bar({ i, on, clock, level, color }: { i: number; on: boolean; clock: SharedValue<number>; level?: SharedValue<number>; color: string }) {
  const st = useAnimatedStyle(() => {
    if (!on) return { height: REST[i] };
    // Жеңіл толқын әрқашан бар, дауыс қатайған сайын биіктей түседі.
    const wave = (Math.sin(clock.get() / 130 + i * 1.7) + 1) / 2;
    const v = level ? level.get() : 0;
    return { height: 4 + (MAX - 4) * Math.min(1, 0.22 * wave + v * (0.45 + 0.55 * wave) * (i === 0 || i === 4 ? 0.6 : 1)) };
  }, [on, i]);
  return <Animated.View style={[{ width: 2.2, borderRadius: 1.1, backgroundColor: color }, st]} />;
}

/** Дауыс батырмасының белгісі: бес таяқша. Тыңдап тұрғанда дауыспен бірге қозғалады. */
export function VoiceBars({ on, level, color }: { on: boolean; level?: SharedValue<number>; color: string }) {
  const still = useReducedMotion();
  const clock = useSharedValue(0);
  const tick = useCallback((f: FrameInfo) => { 'worklet'; clock.set(f.timeSinceFirstFrame); }, [clock]);
  const frames = useFrameCallback(tick, false);
  React.useEffect(() => { frames.setActive(on && !still); }, [on, still, frames]);
  return (
    <View style={{ height: MAX, flexDirection: 'row', alignItems: 'center', gap: 1.8 }}>
      {REST.map((_, i) => <Bar key={i} i={i} on={on} clock={clock} level={level} color={color} />)}
    </View>
  );
}
