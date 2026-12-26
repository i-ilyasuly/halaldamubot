import React, { useEffect } from 'react';
import Animated, { cancelAnimation, Easing, useAnimatedStyle, useReducedMotion, useSharedValue, withDelay, withRepeat, withSequence, withTiming } from 'react-native-reanimated';

// Оң қол, Fluent Emoji 3D (MIT): iPhone смайлигінің өзі Apple меншігі, оны қосымшаға салуға болмайды.
const HAND = require('../../assets/emoji/wave.webp');
const swing = (deg: number, ms = 190) => withTiming(deg, { duration: ms, easing: Easing.inOut(Easing.quad) });

/** Бұлғап тұрған қол: екі рет баяу бұлғайды, сосын демалады. */
export function WavingHand({ size }: { size: number }) {
  const still = useReducedMotion();
  const deg = useSharedValue(0);
  useEffect(() => {
    if (still) return;
    deg.set(withRepeat(withDelay(700, withSequence(swing(12), swing(-9, 260), swing(12, 260), swing(-9, 260), swing(0, 220), withDelay(2200, swing(0, 1)))), -1));
    return () => cancelAnimation(deg);
  }, [still, deg]);
  const st = useAnimatedStyle(() => ({ transform: [{ rotate: `${deg.get()}deg` }] }));
  return (
    <Animated.Image source={HAND} fadeDuration={0} style={[{ width: size, height: size, transformOrigin: '70% 88%' }, st]} />
  );
}
