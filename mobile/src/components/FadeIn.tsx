import React, { useEffect, useRef, useState } from 'react';
import { Animated, Easing, LayoutChangeEvent, StyleProp, View, ViewStyle } from 'react-native';
import { QUICK } from '../theme/motion';

// Жеңіл пайда болу анимациясы (жаңа хабарлама, мәзір).
export function FadeIn({ children, on = true, from = 4, style }: { children: React.ReactNode; on?: boolean; from?: number; style?: ViewStyle }) {
  const v = useRef(new Animated.Value(on ? 0 : 1)).current;
  useEffect(() => {
    if (on) Animated.timing(v, { toValue: 1, duration: 150, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start();
  }, [on, v]);
  return (
    <Animated.View style={[style, { opacity: v, transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [from, 0] }) }] }]}>
      {children}
    </Animated.View>
  );
}

/** Чаттағы жауаптың жайлап көрінуі. on пен delay алғаш салынғанда ғана қаралады.
 *  Әдейі анимация қозғалтқышынсыз, жай ғана күймен: телефон бос емес сәтте қозғалтқыштың (reanimated не native driver)
 *  «0» кадры соңғы болып түсіп, дайын жауап мөлдір күйінде қатып қалатын (эмуляторда ұсталды, 2026-12-26). */
export function Appear({ children, on = true, delay = 0, style, onLayout }: { children: React.ReactNode; on?: boolean; delay?: number; style?: StyleProp<ViewStyle>; onLayout?: (e: LayoutChangeEvent) => void }) {
  const [opacity, setOpacity] = useState(on ? 0 : 1);
  useEffect(() => {
    if (opacity === 1) return;
    const begin = Date.now() + delay;
    let timer: ReturnType<typeof setTimeout>;
    const step = () => {
      const k = Math.min(1, (Date.now() - begin + 16) / QUICK);
      setOpacity(1 - (1 - k) ** 3);
      if (k < 1) timer = setTimeout(step, 16);
    };
    timer = setTimeout(step, delay);
    return () => clearTimeout(timer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <View onLayout={onLayout} style={[style, { opacity }]}>{children}</View>;
}
