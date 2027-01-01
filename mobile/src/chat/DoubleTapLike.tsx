import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { LayoutChangeEvent, StyleProp, View, ViewStyle } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import Animated, {
  Easing, useAnimatedStyle, useReducedMotion, useSharedValue, withDelay, withSequence, withTiming,
} from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { Icon } from '../components/Icon';
import { useHue } from '../theme/hue';
import { SHADOW } from '../theme/shadow';
import { useTheme } from '../theme/useTheme';
import { haptic } from '../theme/haptics';

const BADGE = 68;
const IN_MS = 180;
const HOLD_MS = 340;
const OUT_MS = 240;
// Android TextView екі рет басқанда сөзді 300 мс аралығында белгілейді; бірінші қысқа түртуден кейін
// мәтін белгілеуін 340 мс-қа өшіріп, екінші түртуді тек лайкке қалдырамыз. Ұзақ басып тұруға (>260 мс) тиіспейді.
const LOCK_MS = 340;

const SelectableContext = createContext(true);

/** Мәтін белгілеуге (select) рұқсат па: DoubleTapLike сыртында әрқашан true. */
export function useSelectable(): boolean {
  return useContext(SelectableContext);
}

type Burst = { key: number; x: number; y: number };

function LikeBurst({ x, y, onDone }: { x: number; y: number; onDone: () => void }) {
  const { c, scheme } = useTheme();
  const hue = useHue();
  const reduce = useReducedMotion();
  const opacity = useSharedValue(0);
  const scale = useSharedValue(reduce ? 1 : 0.86);
  const dy = useSharedValue(reduce ? 0 : 6);
  const color = hue('up', c.brandPrimary);

  useEffect(() => {
    const enter = { duration: IN_MS, easing: Easing.out(Easing.cubic) };
    const exit = { duration: OUT_MS, easing: Easing.in(Easing.cubic) };
    opacity.set(withSequence(withTiming(1, enter), withDelay(HOLD_MS, withTiming(0, exit))));
    if (!reduce) {
      scale.set(withSequence(withTiming(1, enter), withDelay(HOLD_MS, withTiming(0.95, exit))));
      dy.set(withSequence(withTiming(0, enter), withDelay(HOLD_MS, withTiming(-6, exit))));
    }
    const timer = setTimeout(onDone, IN_MS + HOLD_MS + OUT_MS + 40);
    return () => clearTimeout(timer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const anim = useAnimatedStyle(() => ({
    opacity: opacity.get(),
    transform: [{ translateY: dy.get() }, { scale: scale.get() }],
  }));

  return (
    <Animated.View
      pointerEvents="none"
      accessible={false}
      style={[
        {
          position: 'absolute',
          zIndex: 10,
          left: x - BADGE / 2,
          top: y - BADGE / 2,
          width: BADGE,
          height: BADGE,
          borderRadius: BADGE / 2,
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: scheme === 'dark' ? 'rgba(21, 27, 24, 0.94)' : 'rgba(243, 246, 244, 0.95)',
          borderWidth: 1,
          borderColor: `${color}${scheme === 'dark' ? '40' : '2E'}`,
          boxShadow: SHADOW.lift,
        },
        anim,
      ]}
    >
      <Icon name="up" color={color} size={32} />
    </Animated.View>
  );
}

/** ЖИ жауабының мәтінін екі рет басқанда астындағы «ұнады» батырмасын басып, сол белгішені байсалды көрсетеді. */
export function DoubleTapLike({
  enabled,
  liked,
  onLike,
  style,
  children,
}: {
  enabled: boolean;
  liked: boolean;
  onLike: () => void;
  style?: StyleProp<ViewStyle>;
  children: React.ReactNode;
}) {
  const box = useRef({ w: 0, h: 0 });
  const likedRef = useRef(liked);
  const onLikeRef = useRef(onLike);
  likedRef.current = liked;
  onLikeRef.current = onLike;

  const seq = useRef(0);
  const [burst, setBurst] = useState<Burst | null>(null);
  const [lockSelect, setLockSelect] = useState(false);
  const lockTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const downAt = useSharedValue(0);
  const downX = useSharedValue(0);
  const downY = useSharedValue(0);
  const moved = useSharedValue(false);

  useEffect(() => () => {
    if (lockTimer.current) clearTimeout(lockTimer.current);
  }, []);

  const suppressSelect = useCallback((ms: number = LOCK_MS) => {
    setLockSelect(true);
    const sel = (globalThis as { getSelection?: () => { removeAllRanges?: () => void } | null }).getSelection?.();
    sel?.removeAllRanges?.();
    if (lockTimer.current) clearTimeout(lockTimer.current);
    lockTimer.current = setTimeout(() => {
      lockTimer.current = null;
      setLockSelect(false);
    }, ms);
  }, []);

  const onLayout = useCallback((e: LayoutChangeEvent) => {
    box.current = { w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height };
  }, []);

  const trigger = useCallback((rawX: number, rawY: number) => {
    suppressSelect(LOCK_MS);
    haptic.soft();
    const { w, h } = box.current;
    const pad = BADGE / 2 + 4;
    const x = w > pad * 2 ? Math.min(w - pad, Math.max(pad, rawX)) : w > 0 ? w / 2 : Math.max(pad, rawX);
    const y = h > pad * 2 ? Math.min(h - pad, Math.max(pad, rawY)) : h > 0 ? h / 2 : Math.max(pad, rawY);
    seq.current += 1;
    setBurst({ key: seq.current, x, y });
    // Бұрыннан «ұнады» тұрса (Instagram-дағыдай) өшірмейді және қайта сұрау жібермейді, тек анимацияны көрсетеді.
    if (!likedRef.current) onLikeRef.current();
  }, [suppressSelect]);

  const tap = useMemo(
    () =>
      Gesture.Tap()
        .enabled(enabled)
        .numberOfTaps(2)
        .maxDuration(260)
        .maxDelay(280)
        .maxDistance(24)
        .onTouchesDown((e) => {
          'worklet';
          const pt = e.changedTouches[0];
          if (!pt || e.numberOfTouches > 1) {
            moved.set(true);
            return;
          }
          downAt.set(Date.now());
          downX.set(pt.absoluteX);
          downY.set(pt.absoluteY);
          moved.set(false);
        })
        .onTouchesMove((e) => {
          'worklet';
          const pt = e.changedTouches[0];
          if (!pt || moved.get()) return;
          if (Math.hypot(pt.absoluteX - downX.get(), pt.absoluteY - downY.get()) > 16) {
            moved.set(true);
          }
        })
        .onTouchesUp(() => {
          'worklet';
          // Тек қысқа түртуде (<260 мс, жылжымаған) екінші түрту мәтінді белгілеп кетпеуі үшін уақытша бұғаттаймыз.
          // Ұзақ басып тұрса (>260 мс), тиіспейміз — Android/iOS мәтін белгілеуі қалыпты ашылады.
          if (!moved.get() && Date.now() - downAt.get() <= 260) {
            scheduleOnRN(suppressSelect, LOCK_MS);
          }
        })
        .onEnd((e, ok) => {
          'worklet';
          if (!ok) return;
          scheduleOnRN(trigger, e.x, e.y);
        }),
    [enabled, suppressSelect, trigger, downAt, downX, downY, moved],
  );

  return (
    <GestureDetector gesture={tap}>
      <View
        collapsable={false}
        pointerEvents={lockSelect ? 'box-only' : 'auto'}
        onLayout={onLayout}
        style={[{ position: 'relative' }, style]}
      >
        <SelectableContext.Provider value={!lockSelect}>
          {children}
        </SelectableContext.Provider>
        {burst ? (
          <LikeBurst
            key={burst.key}
            x={burst.x}
            y={burst.y}
            onDone={() => setBurst((cur) => (cur?.key === burst.key ? null : cur))}
          />
        ) : null}
      </View>
    </GestureDetector>
  );
}
