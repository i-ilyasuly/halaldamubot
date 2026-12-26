import React, { useEffect, useRef, useState } from 'react';
import { Animated, Easing, LayoutChangeEvent, StyleProp, ViewStyle } from 'react-native';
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
 *  Анимация іске қосылмай қалса да, мазмұн міндетті түрде көрінеді: бұрын reanimated-тың entering-і сирек тоқтап қалып,
 *  дайын жауап мөлдір күйде қалатын (эмуляторда ұсталды, 2026-12-26). */
export function Appear({ children, on = true, delay = 0, style, onLayout }: { children: React.ReactNode; on?: boolean; delay?: number; style?: StyleProp<ViewStyle>; onLayout?: (e: LayoutChangeEvent) => void }) {
  const [shown, setShown] = useState(!on);
  const v = useRef(new Animated.Value(on ? 0 : 1)).current;
  const wait = useRef(delay).current;
  useEffect(() => {
    if (shown) return;
    Animated.timing(v, { toValue: 1, delay: wait, duration: QUICK, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start();
    const timer = setTimeout(() => setShown(true), wait + QUICK + 80);
    return () => clearTimeout(timer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <Animated.View onLayout={onLayout} style={[style, { opacity: shown ? 1 : v }]}>{children}</Animated.View>;
}
