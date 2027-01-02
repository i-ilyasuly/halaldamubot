import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { LayoutChangeEvent, Platform, StyleProp, View, ViewStyle } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import Animated, {
  Easing, useAnimatedStyle, useReducedMotion, useSharedValue, withDelay, withSequence, withSpring, withTiming,
} from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { Icon } from '../components/Icon';
import { useHue } from '../theme/hue';
import { useTheme } from '../theme/useTheme';
import { haptic } from '../theme/haptics';

const isWeb = Platform.OS === 'web';
const ICON_SIZE = 40;
const ICON_BOX = 48;
// Екі рет басқан нүктеден солға әрі жоғары ығыстыру — саусақ белгішені жауып қалмайды.
const OFFSET_LEFT = 42;
const OFFSET_UP = 52;
const TOTAL_MS = 900;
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
  const { c } = useTheme();
  const hue = useHue();
  const reduce = useReducedMotion();
  const opacity = useSharedValue(0);
  const scale = useSharedValue(reduce ? 1 : 0.32);
  const dx = useSharedValue(reduce ? 0 : 12);
  const dy = useSharedValue(reduce ? 0 : 18);
  const rot = useSharedValue(reduce ? 0 : -20);
  const color = hue('up', c.brandPrimary);

  useEffect(() => {
    if (reduce) {
      opacity.set(withSequence(
        withTiming(1, { duration: 150, easing: Easing.out(Easing.cubic) }),
        withDelay(360, withTiming(0, { duration: 240, easing: Easing.in(Easing.cubic) })),
      ));
      const timer = setTimeout(onDone, 780);
      return () => clearTimeout(timer);
    }

    // Байсалды, бірақ жанды әрі қимылшаң қимыл: серпімді шығу + екі жаққа нәзік шайқалу + жоғары баяу қалқып еріп кету.
    opacity.set(withSequence(
      withTiming(1, { duration: 135, easing: Easing.out(Easing.cubic) }),
      withDelay(430, withTiming(0, { duration: 315, easing: Easing.inOut(Easing.cubic) })),
    ));
    scale.set(withSequence(
      withSpring(1.18, { damping: 10, stiffness: 280, mass: 0.72 }),
      withSpring(0.96, { damping: 13, stiffness: 220, mass: 0.8 }),
      withTiming(1.04, { duration: 130, easing: Easing.inOut(Easing.sin) }),
      withTiming(0.86, { duration: 290, easing: Easing.in(Easing.cubic) }),
    ));
    dx.set(withSequence(
      withTiming(-4, { duration: 220, easing: Easing.out(Easing.cubic) }),
      withTiming(2, { duration: 210, easing: Easing.inOut(Easing.sin) }),
      withTiming(-6, { duration: 430, easing: Easing.inOut(Easing.quad) }),
    ));
    dy.set(withSequence(
      withTiming(-6, { duration: 210, easing: Easing.out(Easing.back(1.25)) }),
      withTiming(-16, { duration: 320, easing: Easing.inOut(Easing.sin) }),
      withTiming(-34, { duration: 340, easing: Easing.in(Easing.quad) }),
    ));
    rot.set(withSequence(
      withTiming(13, { duration: 155, easing: Easing.out(Easing.cubic) }),
      withTiming(-9, { duration: 135, easing: Easing.inOut(Easing.sin) }),
      withTiming(5, { duration: 130, easing: Easing.inOut(Easing.sin) }),
      withTiming(-2, { duration: 140, easing: Easing.inOut(Easing.sin) }),
      withTiming(-9, { duration: 310, easing: Easing.inOut(Easing.quad) }),
    ));

    const timer = setTimeout(onDone, TOTAL_MS);
    return () => clearTimeout(timer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const anim = useAnimatedStyle(() => ({
    opacity: opacity.get(),
    transform: [
      { translateX: dx.get() },
      { translateY: dy.get() },
      { rotate: `${rot.get()}deg` },
      { scale: scale.get() },
    ],
  }));

  return (
    <Animated.View
      pointerEvents="none"
      accessible={false}
      style={[
        {
          position: 'absolute',
          zIndex: 10,
          left: x - ICON_BOX / 2,
          top: y - ICON_BOX / 2,
          width: ICON_BOX,
          height: ICON_BOX,
          alignItems: 'center',
          justifyContent: 'center',
        },
        anim,
      ]}
    >
      <Icon name="up" color={color} size={ICON_SIZE} />
    </Animated.View>
  );
}

/** ЖИ жауабының мәтінін екі рет басқанда астындағы «ұнады» батырмасын басып, сол белгішені байсалды әрі жанды көрсетеді. */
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
    const padX = ICON_BOX / 2 + 4;
    const shiftedX = rawX - OFFSET_LEFT;
    const shiftedY = rawY - OFFSET_UP;
    const x = w > padX * 2 ? Math.min(w - padX, Math.max(padX, shiftedX)) : w > 0 ? Math.max(padX, w * 0.35) : Math.max(padX, shiftedX);
    // Жоғарғы жақта бірінші жолға тигенде де саусақтан жоғары шығуы үшін аздап теріс top (-20) рұқсат етіледі.
    const y = h > 0 ? Math.min(h - ICON_BOX / 2, Math.max(-20, shiftedY)) : shiftedY;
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
          // Тек native (Android/iOS) қысқа түртуде (<260 мс, жылжымаған) екінші түрту мәтінді белгілеп кетпеуі үшін уақытша бұғаттаймыз.
          // Web-те pointerEvents/selection өзгертуі ішкі Pressable мен жасыл сілтемелердің click оқиғасын жұтып қояды.
          if (!isWeb && !moved.get() && Date.now() - downAt.get() <= 260) {
            scheduleOnRN(suppressSelect, LOCK_MS);
          }
        })
        .onEnd((e, ok) => {
          'worklet';
          if (!ok) return;
          scheduleOnRN(trigger, e.x, e.y);
        }),
    [enabled, isWeb, suppressSelect, trigger, downAt, downX, downY, moved],
  );

  return (
    <GestureDetector gesture={tap} touchAction="pan-y">
      <View
        collapsable={false}
        pointerEvents="auto"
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
