import React from 'react';
import { Modal, Pressable, StyleSheet, useWindowDimensions } from 'react-native';
import { Gesture, GestureDetector, GestureHandlerRootView } from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { t } from '../i18n';
import { dimmed, EASE } from '../theme/motion';
import { Icon } from './Icon';

const MAX = 5, ease = { duration: 180, easing: EASE };

function Zoomable({ uri }: { uri: string }) {
  const { width, height } = useWindowDimensions();
  const scale = useSharedValue(1), x = useSharedValue(0), y = useSharedValue(0);
  const from = useSharedValue({ scale: 1, x: 0, y: 0 });
  // Сурет экраннан шығып кетпейді; бастапқы өлшемінде ортада тұрады.
  const settle = () => {
    'worklet';
    const s = Math.min(MAX, Math.max(1, scale.get()));
    const mx = (width * (s - 1)) / 2, my = (height * (s - 1)) / 2;
    scale.set(withTiming(s, ease));
    x.set(withTiming(Math.min(mx, Math.max(-mx, x.get())), ease));
    y.set(withTiming(Math.min(my, Math.max(-my, y.get())), ease));
  };
  const keep = () => { 'worklet'; from.set({ scale: scale.get(), x: x.get(), y: y.get() }); };
  const pinch = Gesture.Pinch().onStart(keep).onUpdate((e) => { scale.set(Math.max(0.8, from.get().scale * e.scale)); }).onEnd(settle);
  const pan = Gesture.Pan().averageTouches(true).onStart(keep)
    .onUpdate((e) => { if (scale.get() > 1) { x.set(from.get().x + e.translationX); y.set(from.get().y + e.translationY); } }).onEnd(settle);
  const twice = Gesture.Tap().numberOfTaps(2).onEnd(() => { scale.set(withTiming(scale.get() > 1 ? 1 : 2.5, ease)); x.set(withTiming(0, ease)); y.set(withTiming(0, ease)); });
  const st = useAnimatedStyle(() => ({ transform: [{ translateX: x.get() }, { translateY: y.get() }, { scale: scale.get() }] }));
  return (
    <GestureDetector gesture={Gesture.Simultaneous(pinch, pan, twice)}>
      <Animated.Image source={{ uri }} resizeMode="contain" style={[{ flex: 1 }, st]} />
    </GestureDetector>
  );
}

/** Суретті толық экранда көру: екі саусақпен не екі рет басып үлкейту; × не телефонның «артқа» батырмасымен жабу. */
export function PhotoViewer({ uri, onClose }: { uri: string | null; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={!!uri} transparent animationType="fade" statusBarTranslucent navigationBarTranslucent onRequestClose={onClose}>
      <GestureHandlerRootView style={[StyleSheet.absoluteFill, { backgroundColor: '#000' }]}>
        {uri ? <Zoomable key={uri} uri={uri} /> : null}
        <Pressable onPress={onClose} hitSlop={10} accessibilityRole="button" accessibilityLabel={t('photo.close')}
          style={({ pressed }) => ({ position: 'absolute', right: 14, top: insets.top + 10, width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(60,60,64,0.75)', opacity: dimmed(pressed) })}>
          <Icon name="close" color="#ffffff" size={22} />
        </Pressable>
      </GestureHandlerRootView>
    </Modal>
  );
}
