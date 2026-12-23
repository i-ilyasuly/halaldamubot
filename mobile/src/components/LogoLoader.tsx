import React, { useEffect } from 'react';
import { Image, View } from 'react-native';
import Animated, { Easing, useAnimatedStyle, useSharedValue, withRepeat, withTiming } from 'react-native-reanimated';

const TURN_MS = 6000; // бір толық айналым
const ART = {
  ring: require('../../assets/loader/ring.png'),
  text: require('../../assets/loader/text.png'),
  plate: require('../../assets/loader/plate.png'),
  diamond: require('../../assets/loader/diamond.png'),
  square: require('../../assets/loader/square.png'),
};

/** Күту белгісі: логотиптің оюы мен қиғаш төртбұрышы сағат тілімен, жазуы қарсы айналады; ортасы қозғалмайды. */
export function LogoLoader({ size = 40 }: { size?: number }) {
  const turn = useSharedValue(0);
  useEffect(() => { turn.set(withRepeat(withTiming(360, { duration: TURN_MS, easing: Easing.linear }), -1)); }, [turn]);
  const right = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get()}deg` }] }));
  const left = useAnimatedStyle(() => ({ transform: [{ rotate: `${-turn.get()}deg` }] }));
  const box = { position: 'absolute' as const, left: 0, top: 0, width: size, height: size };
  return (
    <View style={{ width: size, height: size }} accessible={false}>
      <Animated.Image source={ART.ring} style={[box, right]} />
      <Animated.Image source={ART.text} style={[box, left]} />
      <Image source={ART.plate} style={box} />
      <Animated.Image source={ART.diamond} style={[box, right]} />
      <Image source={ART.square} style={box} />
    </View>
  );
}
