import React, { useCallback, useEffect, useMemo } from 'react';
import { GestureResponderEvent, View } from 'react-native';
import Animated, { FrameInfo, makeMutable, SharedValue, useAnimatedStyle, useFrameCallback, useSharedValue } from 'react-native-reanimated';
import { hide } from '../theme/motion';
import { useTheme } from '../theme/useTheme';
import { COUNT, createWorld, Env, Finger, sizeOf, step, World } from './physics';

type Spot = { x: number; y: number; r: number; o: number };
const NOWHERE: Finger = { on: false, x: 0, y: 0, vx: 0, vy: 0 };
const TICK = 0.0105; // 120 Гц экранда екінші кадр сайын: батареяны үнемдейді

// Күндізгі ақ бетте ақ қар көрінбейді: аязды көгілдір.
const INK = { light: '#86aed6', dark: '#ffffff' } as const;

const Crystal = React.memo(function Crystal({ at, size, color }: { at: SharedValue<Spot>; size: number; color: string }) {
  const style = useAnimatedStyle(() => {
    const s = at.get();
    return { opacity: s.o, transform: [{ translateX: s.x }, { translateY: s.y }, { rotate: `${s.r}rad` }] };
  });
  return <Animated.Image source={require('../../assets/snow/crystal.png')} fadeDuration={0} style={[{ position: 'absolute', left: -size / 2, top: -size / 2, width: size, height: size, tintColor: color }, style]} />;
});

/** Саусақтың ізі: чат бетінің түбіндегі View-ға `touch` өрістері беріледі. Айналдыру мен басуға кедергі жасамайды. */
export function useFinger() {
  const finger = useSharedValue<Finger>(NOWHERE);
  return useMemo(() => {
    let last = 0;
    const go = (x: number, y: number) => {
      const now = Date.now(), was = finger.get(), dt = Math.max(8, now - last) / 1000, same = was.on && now - last < 120;
      finger.set({ on: true, x, y, vx: same ? was.vx * 0.4 + ((x - was.x) / dt) * 0.6 : 0, vy: same ? was.vy * 0.4 + ((y - was.y) / dt) * 0.6 : 0 });
      last = now;
    };
    const lift = () => finger.set(NOWHERE);
    const spot = { x: 0, y: 0, at: 0 };          // саусақтың соңғы белгілі орны
    let drag: { x: number; y: number; from: number } | null = null;
    const onMove = (e: GestureResponderEvent) => { const p = e.nativeEvent.touches?.[0] ?? e.nativeEvent; spot.x = p.pageX; spot.y = p.pageY; spot.at = Date.now(); drag = null; go(p.pageX, p.pageY); };
    return {
      finger,
      touch: { onTouchStart: onMove, onTouchMove: onMove, onTouchEnd: lift, onTouchCancel: lift },
      // Чат сырғи бастағанда Android саусақты беттен тартып алады (onTouchCancel). Бірақ мәтін саусақпен бірге жүреді,
      // сондықтан саусақтың орны сырғу мөлшерінен белгілі: қар одан бәрібір қашады (Патша, 2026-12-29).
      scroll: {
        begin: (offset: number) => { drag = Date.now() - spot.at < 600 ? { x: spot.x, y: spot.y, from: offset } : null; },
        move: (offset: number) => { if (drag) go(drag.x, drag.y - (offset - drag.from)); },
        end: () => { drag = null; lift(); },
      },
    };
  }, [finger]);
}

/** Жауып тұрған қар. Мәтін мен батырмаларға кедергі жасамайды: қабаттың өзі басылмайды. run — бет көрініп тұр ма. */
export function Snow({ env, finger, run }: { env: Env; finger: SharedValue<Finger>; run: boolean }) {
  const { scheme } = useTheme();
  const cells = useMemo(() => Array.from({ length: COUNT }, () => makeMutable<Spot>({ x: 0, y: -99, r: 0, o: 0 })), []);
  const seed = useMemo(() => Date.now() % 1e6, []);
  const world = useSharedValue<World | null>(null);
  const place = useSharedValue(env);
  const rest = useSharedValue(0);
  useEffect(() => { place.set(env); }, [env, place]);

  const tick = useCallback((f: FrameInfo) => {
    'worklet';
    const dt = rest.get() + Math.min(0.05, (f.timeSincePreviousFrame ?? 16) / 1000);
    if (dt < TICK) { rest.set(dt); return; }
    rest.set(0);
    const e = place.get();
    if (e.h <= 0) return;
    let w = world.get();
    if (!w) { w = createWorld(e, seed); world.set(w); }
    const moved: number[] = [];
    step(w, Math.min(dt, 0.05), e, finger.get(), moved);
    for (let k = 0; k < moved.length; k++) { const c = w.flakes[moved[k]]; cells[moved[k]].set({ x: c.x, y: c.y + c.b, r: c.r, o: c.o }); }
  }, [cells, finger, place, rest, seed, world]);
  const loop = useFrameCallback(tick, false);
  useEffect(() => { loop.setActive(run); return () => loop.setActive(false); }, [loop, run]);

  return (
    <Animated.View exiting={hide} pointerEvents="none" style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
      <View style={{ position: 'absolute', left: 0, top: 0 }}>
        {cells.map((at, i) => <Crystal key={i} at={at} size={sizeOf(i)} color={INK[scheme]} />)}
      </View>
    </Animated.View>
  );
}
