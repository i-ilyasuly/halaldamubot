import React, { useRef, useState } from 'react';
import { PixelRatio, StyleSheet, useWindowDimensions, View } from 'react-native';
import Animated, { Extrapolation, interpolate, useAnimatedStyle, useSharedValue, withDelay, withSpring, withTiming } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { EASE } from '../theme/motion';
import { useTheme } from '../theme/useTheme';
import { BUBBLE, BubbleText } from '../components/ChatThread';

// Жіберу қимылы. Сандар Патшаның 2026-12-24 видеосынан (екінші жіберу) кадр-кадрымен өлшенген:
// көпіршік жазудың үстінде пайда болады, жолақтан сәл көтеріледі, сосын оңға-жоғары ұшып, орнына жұмсақ қонады.
// Көлденең қозғалыс тігінен тезірек, сондықтан жолы түзу емес, доғал. Ескі хабарламалар дәл сол RISE қимылымен сырғиды.
export const FLIGHT = { lift: 16, liftAt: 63, liftMs: 64, start: 162 } as const;
export const RISE = { stiffness: 296, damping: 26.25, mass: 1 } as const;   // тігінен: 2% асып барып қайтады
const ACROSS = { stiffness: 1328, damping: 62.2, mass: 1 } as const;        // көлденең

export type Launch = {
  id: string; text: string;
  x: number; y: number;              // көпіршіктің жазу жолағындағы орны (жазуы жазылған мәтіннің үстіне түседі)
  land: (height: number) => number;  // чаттағы орнының жоғарғы шеті
};

export function SendFlight({ launch, onLand }: { launch: Launch; onLand: () => void }) {
  const { c } = useTheme();
  const { width } = useWindowDimensions();
  const [born] = useState(() => Date.now());
  const started = useRef(false);
  const alpha = useSharedValue(0.6);
  const lift = useSharedValue(0);
  const up = useSharedValue(0);
  const across = useSharedValue(0);
  const endX = useSharedValue(launch.x);
  const endY = useSharedValue(launch.y);
  const { x, y } = launch;

  const begin = (w: number, h: number) => {
    if (started.current) return;
    started.current = true;
    const past = Date.now() - born; // баяу телефонда өлшеу кешіксе, кідіріс сонша қысқарады
    const at = (ms: number) => Math.max(0, ms - past);
    endX.set(PixelRatio.roundToNearestPixel(width - BUBBLE.edge - w));
    endY.set(PixelRatio.roundToNearestPixel(launch.land(h)));
    alpha.set(withDelay(at(FLIGHT.liftAt), withTiming(1, { duration: 30 })));
    lift.set(withDelay(at(FLIGHT.liftAt), withTiming(1, { duration: FLIGHT.liftMs, easing: EASE })));
    across.set(withDelay(at(FLIGHT.start), withSpring(1, ACROSS)));
    up.set(withDelay(at(FLIGHT.start), withSpring(1, RISE, (done) => { 'worklet'; if (done) scheduleOnRN(onLand); })));
  };

  const move = useAnimatedStyle(() => {
    const from = y - FLIGHT.lift * lift.get();
    return { opacity: alpha.get(), transform: [{ translateX: x + (endX.get() - x) * across.get() }, { translateY: from + (endY.get() - from) * up.get() }] };
  });
  // Жолда көпіршік сәл тар әрі биік, қонғанда өз пішініне келеді.
  const shape = useAnimatedStyle(() => ({
    transform: [
      { scaleX: interpolate(up.get(), [0, 0.6, 1, 1.02], [0.927, 0.969, 1, 1.02], Extrapolation.CLAMP) },
      { scaleY: interpolate(up.get(), [0, 0.35, 0.6, 0.9, 1, 1.02], [1.1, 1.1, 1.077, 1.05, 1, 0.974], Extrapolation.CLAMP) },
    ],
  }));
  const shade = useAnimatedStyle(() => ({ opacity: Math.max(0, 1 - up.get()) }));
  const fill = { ...StyleSheet.absoluteFill, borderRadius: BUBBLE.radius, backgroundColor: c.bubbleUser };

  return (
    <View pointerEvents="none" style={{ position: 'absolute', left: 0, top: 0, width, alignItems: 'flex-start' }}>
      <Animated.View onLayout={(e) => begin(e.nativeEvent.layout.width, e.nativeEvent.layout.height)} style={[{ maxWidth: BUBBLE.max(width) }, move]}>
        <Animated.View style={[StyleSheet.absoluteFill, shape]}>
          <Animated.View style={[fill, { elevation: 5, shadowColor: '#000', shadowOpacity: 0.12, shadowRadius: 8, shadowOffset: { width: 0, height: 4 } }, shade]} />
          <View style={fill} />
        </Animated.View>
        <BubbleText text={launch.text} />
      </Animated.View>
    </View>
  );
}
