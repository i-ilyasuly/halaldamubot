import React, { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { cancelAnimation, Easing, useAnimatedStyle, useSharedValue, withRepeat, withTiming } from 'react-native-reanimated';
import Svg, { Path } from 'react-native-svg';
import { GLYPHS, UI_GLYPH } from '../theme/glyphs';

const [CLOUD, ...ARROWS] = GLYPHS[UI_GLYPH.update];
const TURN = 1100, SIZE = 24;

/** Жаңарту иконкасы: жүктеліп жатқанда бұлт орнында тұрады, айналасындағы жебелер ғана айналады. */
export function UpdateIcon({ busy, color }: { busy: boolean; color: string }) {
  const turn = useSharedValue(0);
  useEffect(() => {
    if (busy) turn.set(withRepeat(withTiming(turn.get() + 1, { duration: TURN, easing: Easing.linear }), -1));
    else if (turn.get()) { // жарты жолда тоқтап қалмайды: айналымын аяқтайды
      const end = Math.ceil(turn.get());
      cancelAnimation(turn);
      turn.set(withTiming(end, { duration: Math.max(200, (end - turn.get()) * TURN), easing: Easing.out(Easing.quad) }, (done) => { if (done) turn.set(0); }));
    }
  }, [busy, turn]);
  const style = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get() * 360}deg` }] }));
  return (
    <View style={{ width: SIZE, height: SIZE }}>
      <Svg width={SIZE} height={SIZE} viewBox="0 0 24 24"><Path d={CLOUD[0]} fill={color} /></Svg>
      <Animated.View style={[{ position: 'absolute', inset: 0 }, style]}>
        <Svg width={SIZE} height={SIZE} viewBox="0 0 24 24">{ARROWS.map(([d], i) => <Path key={i} d={d} fill={color} />)}</Svg>
      </Animated.View>
    </View>
  );
}
