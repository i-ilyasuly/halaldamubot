// Төменгі мәзір: көрінісі Claude қосымшасындағыдай (жақтаусыз, белгішелер алшақ, астында жалпақ фон),
// қимылдары Medeo таб-барынан: белсенді таб астында 61×43 «таблетка»; басқанда ескі орнында сөніп, жаңасында пайда болады;
// Патшаның 2026-12-24 сөзімен серпіліп-секіретін бөлігі алынды: белгішелер секірмейді, таблетка үлкейіп шықпайды;
// саусақпен сырғытуға болады (жабысқақ созылу, шеттен резеңке); ұзақ басқанда атау көпіршігі.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { Pressable, StyleSheet, Text, View, useWindowDimensions, type LayoutChangeEvent } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import Animated, {
  Easing, FadeIn, FadeOut, useAnimatedStyle, useReducedMotion, useSharedValue,
  withDelay, withSequence, withSpring, withTiming, type SharedValue,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { scheduleOnRN } from 'react-native-worklets';
import { useTheme } from '../theme/useTheme';
import { useKeyboardVisible } from '../theme/useKeyboard';
import { type } from '../theme/type';
import { t, Key } from '../i18n';
import { TAB_GLYPH } from '../theme/glyphs';
import { TILE_ALPHA, TINTS } from '../theme/tiles';
import { Glyph } from './Glyph';
import { BetaTag } from './BetaTag';
import { dimStore } from '../menu/dimStore';

export type TabName = 'chat' | 'scanner' | 'places' | 'profile';
const TABS: Record<TabName, { label: Key }> = { chat: { label: 'tab.chat' }, scanner: { label: 'tab.scanner' }, places: { label: 'tab.places' }, profile: { label: 'prof.title' } };

const PAD = 8, EDGE = 12, MAX_W = 360, PILL_W = 61, PILL_H = 43, ICON = 25, MIST = 32;
export const TAB_BAR_HEIGHT = 64;
/** Экран астынан таб-бардың үстіңгі шетіне дейін. */
export function useTabSpace(): number {
  return Math.max(useSafeAreaInsets().bottom, 12) + TAB_BAR_HEIGHT;
}

const HOP = { stiffness: 420, damping: 42, mass: 1 };
const JELLY = { damping: 34, stiffness: 260, mass: 1 }; // серпілмей қайтады
const PULL = { stiffness: 700, damping: 45, mass: 0.6 };
const GLIDE = { stiffness: 180, damping: 27, mass: 1 };
const STICK = 0.15, STICK_MAX = 5, HYST = 1, FLING_LO = 300, FLING_HI = 1400, STRETCH_MAX = 0.8;
const OVER_MAX = 6, OVER_K = 20, OVER_SQUEEZE = 2, EDGE_MIN = 2.5, TAB_H = 48;
const PREVIEW = 0.3, HOVER_GROW = 0.15;
const SEL_EASE = Easing.bezier(0.2, 0, 0, 1);

// Medeo палитрасының рөлдері: elevated / line / dSurface / ink / ink3.
const PALETTE = {
  light: { elevated: '#ffffff', pill: '#f2f2f3', ink: '#111111', ink3: '#6e6e73' },
  dark: { elevated: '#0e1110', pill: '#222826', ink: '#f5f5f7', ink3: '#8e9491' },
};

/**
 * Табтардың көрінісі (Патша, 2026-12-28: «қазірше жасыл болсын, кейін ақ-қараға ауыстыруымыз ықтимал»).
 * 'green' — ашылғаны жасыл Bulk, 'ink' — ашылғаны толық қара (түнде ақ). Басылмағаны екеуінде де жіңішке сұр сызық.
 */
const TAB_STYLE: 'green' | 'ink' = 'green';

type Props = { names: TabName[]; active: number; onTab: (i: number) => void };

export function TabBar({ names, active, onTab }: Props) {
  const { scheme } = useTheme();
  const c = PALETTE[scheme];
  const { width } = useWindowDimensions();
  const ins = useSafeAreaInsets();
  const reduce = useReducedMotion();
  const kb = useKeyboardVisible();
  const dim = useSyncExternalStore(dimStore.subscribe, dimStore.get);
  const green = (TAB_STYLE as string) === 'green';
  const ink = green ? TINTS[scheme].green : c.ink;
  const pill = green ? TINTS[scheme].green + TILE_ALPHA[scheme] : c.pill;
  const n = names.length;
  // Белгішелер экранды тең бөледі (Claude-тағыдай): орталары width/(n+1) қадаммен.
  const slot = Math.min(width, MAX_W + 2 * EDGE) / (n + 1);
  const capW = n * slot + 2 * PAD;
  const capLeft = (width - capW) / 2;
  const innerW = capW;
  const slots = names.map((_, k) => PAD + k * slot + slot / 2);
  const last = n - 1;
  const rest = active;
  const at = useSharedValue(rest);
  const px = useSharedValue(slots[Math.max(0, rest)]);
  const vis = useSharedValue(rest >= 0 ? 1 : 0);
  const gx = useSharedValue(0);
  const gop = useSharedValue(0);
  const lift = useSharedValue(0);
  const pull = useSharedValue(0);
  const squeeze = useSharedValue(0);
  const fling = useSharedValue(0);
  const dragging = useSharedValue(false);
  const drag = useSharedValue(0);
  const anchor = useSharedValue(-1);
  const fx = useSharedValue(0);
  const dir = useSharedValue(0);
  const swallow = useSharedValue(false);
  const sel = useSharedValue(rest);
  const prevSel = useSharedValue(-1);
  const selT = useSharedValue(1);
  const bx = useSharedValue(slots[Math.max(0, rest)]);
  const [tip, setTip] = useState(-1);
  const held = useRef(-1);

  const select = (k: number, duration: number) => {
    'worklet';
    if (sel.get() === k) return;
    prevSel.set(sel.get());
    sel.set(k);
    selT.set(0);
    selT.set(withTiming(1, { duration, easing: SEL_EASE }));
  };
  const fade = (k: number) => {
    const from = at.get();
    at.set(k);
    if (from >= 0 && vis.get() > 0.01) { gx.set(px.get()); gop.set(vis.get()); gop.set(withTiming(0, { duration: reduce ? 80 : 220, easing: Easing.out(Easing.quad) })); }
    px.set(slots[k]);
    vis.set(0);
    vis.set(withTiming(1, { duration: reduce ? 80 : 200, easing: Easing.out(Easing.quad) }));
  };
  const hide = () => { at.set(-1); vis.set(withTiming(0, { duration: 160 })); };
  const moveTo = (k: number) => { if (k < 0) hide(); else fade(k); };
  useEffect(() => {
    if (dragging.get()) return;
    if (at.get() !== rest) moveTo(rest);
    select(rest, reduce ? 80 : 220);
  }, [rest]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (at.get() >= 0) px.set(slots[at.get()]); }, [slot]); // eslint-disable-line react-hooks/exhaustive-deps

  const press = (v: number) => { lift.set(withTiming(v, { duration: v ? 120 : 180 })); };
  const goTo = (i: number) => {
    setTip(-1);
    if (i < 0 || i >= n) return;
    onTab(i);
  };
  const tapTab = (i: number) => {
    if (at.get() !== i) moveTo(i);
    select(i, reduce ? 80 : 220);
    goTo(i);
  };
  const onHover = (k: number) => setTip(k);
  function dropOn(i: number) { goTo(i); }
  function backToRest() { if (at.get() !== rest) moveTo(rest); }

  const nearest = (x: number) => {
    'worklet';
    let best = 0, d = Infinity;
    for (let k = 0; k < slots.length; k++) { const v = Math.abs(slots[k] - x); if (v < d) { d = v; best = k; } }
    return best;
  };
  const stretchTo = (x: number, a: number) => {
    'worklet';
    if (reduce) return;
    const off = x - slots[a];
    let target = 0, sq = 0;
    if ((a === 0 && off < 0) || (a === last && off > 0)) {
      const r = OVER_MAX * (1 - Math.exp(-Math.abs(off) / OVER_K));
      target = Math.sign(off) * r; sq = r / OVER_MAX;
    } else if (dir.get() !== 0 && Math.sign(off) === dir.get()) {
      target = Math.sign(off) * Math.min(STICK_MAX, STICK * Math.abs(off));
    }
    pull.set(withSpring(target, PULL));
    squeeze.set(withSpring(sq, PULL));
  };
  const pan = Gesture.Pan().activeOffsetX([-10, 10]).failOffsetY([-14, 14])
    .onStart((e) => {
      dragging.set(true);
      swallow.set(true);
      lift.set(withTiming(0, { duration: 120 }));
      const x = e.x;
      fx.set(x); dir.set(0);
      const a = nearest(x);
      if (at.get() !== a) {
        if (at.get() >= 0 && vis.get() > 0.01) { gx.set(px.get()); gop.set(vis.get()); gop.set(withTiming(0, { duration: 180 })); }
        px.set(slots[a]);
      }
      at.set(a); anchor.set(a);
      vis.set(withTiming(1, { duration: 120 }));
      drag.set(withTiming(1, { duration: 120 }));
      bx.set(slots[a]);
      scheduleOnRN(onHover, a);
    })
    .onUpdate((e) => {
      const x = e.x;
      const dx = x - fx.get();
      if (Math.abs(dx) > 0.5) dir.set(dx > 0 ? 1 : -1);
      fx.set(x);
      const cur = anchor.get();
      let a = cur;
      if (Math.abs(x - slots[cur]) > slot / 2 + HYST) a = nearest(x);
      if (a !== cur) {
        anchor.set(a); at.set(a);
        px.set(reduce ? slots[a] : withSpring(slots[a], HOP));
        bx.set(reduce ? slots[a] : withSpring(slots[a], GLIDE));
        scheduleOnRN(onHover, a);
      }
      stretchTo(x, a);
      if (!reduce) {
        const f = Math.max(0, Math.min(1, (Math.abs(e.velocityX) - FLING_LO) / (FLING_HI - FLING_LO))) * Math.sign(e.velocityX);
        fling.set(withSequence(withTiming(f, { duration: 60 }), withDelay(90, withTiming(0, { duration: 240 }))));
      }
    })
    .onEnd(() => {
      const a = anchor.get();
      px.set(reduce ? slots[a] : withSpring(slots[a], HOP));
      select(a, reduce ? 80 : 300);
      scheduleOnRN(dropOn, a);
    })
    .onFinalize((_e, ok) => {
      dragging.set(false);
      anchor.set(-1);
      drag.set(withTiming(0, { duration: 260 }));
      pull.set(withSpring(0, JELLY));
      squeeze.set(withSpring(0, JELLY));
      fling.set(withSpring(0, JELLY));
      scheduleOnRN(setTip, -1);
      if (!ok) scheduleOnRN(backToRest);
    });

  const pillSt = useAnimatedStyle(() => {
    const l = lift.get(), x = px.get(), pl = pull.get(), fl = fling.get();
    const w = PILL_W * (1 + l * 0.1);
    const h = PILL_H * (1 + l * 0.05) - OVER_SQUEEZE * squeeze.get();
    const fw = PILL_W * STRETCH_MAX;
    const left = Math.max(EDGE_MIN, x - w / 2 - Math.max(Math.max(0, -pl), Math.max(0, -fl) * fw));
    const right = Math.min(innerW - EDGE_MIN, x + w / 2 + Math.max(Math.max(0, pl), Math.max(0, fl) * fw));
    return { opacity: vis.get() * (1 - 0.2 * Math.abs(fl)), width: Math.max(0, right - left), height: h, transform: [{ translateX: left }, { translateY: (PILL_H - h) / 2 }] };
  });
  const ghost = useAnimatedStyle(() => ({ opacity: gop.get(), transform: [{ translateX: gx.get() - PILL_W / 2 }] }));

  const padBottom = Math.max(ins.bottom, 12);
  const mistH = MIST + TAB_BAR_HEIGHT + padBottom;
  const gradId = `tabMist-${scheme}`;

  if (kb) return null;
  return (
    <View style={[s.wrap, { paddingBottom: padBottom }]}>
      <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, top: -MIST, height: mistH }}>
        <Svg width={width} height={mistH} viewBox={`0 0 ${width} ${mistH}`}>
          <Defs>
            <LinearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <Stop offset="0%" stopColor={c.elevated} stopOpacity={0} />
              <Stop offset="14%" stopColor={c.elevated} stopOpacity={0.25} />
              <Stop offset="28%" stopColor={c.elevated} stopOpacity={0.62} />
              <Stop offset="42%" stopColor={c.elevated} stopOpacity={0.88} />
              <Stop offset="58%" stopColor={c.elevated} stopOpacity={0.98} />
              <Stop offset="72%" stopColor={c.elevated} stopOpacity={1} />
              <Stop offset="100%" stopColor={c.elevated} stopOpacity={1} />
            </LinearGradient>
          </Defs>
          <Rect x={0} y={0} width={width} height={mistH} fill={`url(#${gradId})`} />
        </Svg>
      </View>
      <View>
        <GestureDetector gesture={pan}>
          <View style={[s.capsule, { width: capW }]}>
            <Animated.View style={[s.pill, { width: PILL_W, backgroundColor: pill }, ghost]} />
            <Animated.View style={[s.pill, { backgroundColor: pill }, pillSt]} />
            {names.map((name, i) => (
              <Pressable
                key={name}
                accessibilityRole="tab"
                accessibilityState={{ selected: i === active }}
                accessibilityLabel={name === 'scanner' ? `${t(TABS[name].label)}, ${t('scan.beta')}` : t(TABS[name].label)}
                delayLongPress={350}
                onPressIn={() => { if (dragging.get()) return; swallow.set(false); if (at.get() === i) press(1); }}
                onLongPress={() => { if (dragging.get() || swallow.get()) return; held.current = i; bx.set(slots[i]); setTip(i); }}
                onPressOut={() => { if (!dragging.get()) press(0); if (held.current === i) { held.current = -1; if (!dragging.get() && !swallow.get()) tapTab(i); } }}
                onPress={() => { if (!swallow.get()) tapTab(i); }}
                style={({ pressed }) => [s.tab, { width: slot, opacity: pressed ? 0.7 : 1 }]}
              >
                <TabIcon idx={i} cx={slots[i]} slot={slot} px={px} drag={drag} sel={sel} prevSel={prevSel} selT={selT}
                  name={name} ink={ink} ink3={c.ink3} on={green ? 'bulk' : 'bold'} />
                {name === 'scanner' ? <View pointerEvents="none" style={s.beta}><BetaTag ring={c.elevated} /></View> : null}
              </Pressable>
            ))}
            {tip >= 0 && names[tip] ? (
              <Bubble label={t(TABS[names[tip]].label)} x={bx} fixedX={slots[tip]} lo={EDGE - capLeft} hi={width - EDGE - capLeft} bg={c.ink} fg={c.elevated} />
            ) : null}
          </View>
        </GestureDetector>
      </View>
      {dim ? <View pointerEvents="none" style={[StyleSheet.absoluteFill, { backgroundColor: '#000', opacity: 0.45 }]} /> : null}
    </View>
  );
}

const APPEAR = { duration: 170, easing: Easing.out(Easing.cubic) };
function Bubble({ label, x, fixedX, lo, hi, bg, fg }: { label: string; x?: SharedValue<number>; fixedX: number; lo: number; hi: number; bg: string; fg: string }) {
  const reduce = useReducedMotion();
  const w = useSharedValue(0);
  const appear = useSharedValue(reduce ? 1 : 0);
  useEffect(() => { if (!reduce) appear.set(withTiming(1, APPEAR)); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const [textW, setTextW] = useState(0);
  const onMeasure = (e: LayoutChangeEvent) => {
    const tw = Math.ceil(e.nativeEvent.layout.width);
    setTextW(tw);
    const bw = tw + 28;
    w.set(w.get() === 0 || reduce ? bw : withSpring(bw, { damping: 26, stiffness: 320, mass: 0.6 }));
  };
  const st = useAnimatedStyle(() => {
    const bw = w.get();
    const cx = x ? x.get() : fixedX;
    const half = bw / 2;
    const center = Math.min(hi - half, Math.max(lo + half, cx));
    const p = appear.get();
    return { width: bw, opacity: Math.min(1, p * 1.25), transform: [{ translateX: center - half }, { translateY: (1 - p) * 4 }] };
  });
  return (
    <View pointerEvents="none" style={s.tipAnchor}>
      <View style={s.measure}><Text numberOfLines={1} style={{ ...type.labelStrong, fontSize: 13 }} onLayout={onMeasure}>{label}</Text></View>
      <Animated.View exiting={FadeOut.duration(150)} style={[s.bubble, { backgroundColor: bg, transformOrigin: 'center bottom' }, st]}>
        <Animated.View key={label} entering={reduce ? undefined : FadeIn.duration(160)} style={{ width: textW + 4 }}>
          <Text numberOfLines={1} style={{ ...type.labelStrong, fontSize: 13, color: fg, textAlign: 'center' }}>{label}</Text>
        </Animated.View>
      </Animated.View>
    </View>
  );
}

// Белгіше төрт қабат: сұр сызық, түсті сызық (сырғытқанда 30%), толған сұр, толған түсті.
function TabIcon({ idx, cx, slot, px, drag, sel, prevSel, selT, name, ink, ink3, on }: {
  idx: number; cx: number; slot: number; px: SharedValue<number>; drag: SharedValue<number>;
  sel: SharedValue<number>; prevSel: SharedValue<number>; selT: SharedValue<number>;
  name: TabName; ink: string; ink3: string; on: 'bulk' | 'bold';
}) {
  const near = (xv: number) => { 'worklet'; return Math.max(0, Math.min(1, 1 - Math.abs(xv - cx) / slot)); };
  const onK = (s0: number, p0: number, t0: number) => { 'worklet'; return s0 === idx ? (p0 === idx ? 1 : t0) : p0 === idx ? 1 - t0 : 0; };
  const move = useAnimatedStyle(() => ({ transform: [{ scale: 1 + HOVER_GROW * near(px.get()) * drag.get() }] }));
  const line = useAnimatedStyle(() => ({ opacity: 1 - Math.min(1, onK(sel.get(), prevSel.get(), selT.get()) * 2.5) }));
  const lineInk = useAnimatedStyle(() => {
    const k = onK(sel.get(), prevSel.get(), selT.get());
    return { opacity: PREVIEW * near(px.get()) * drag.get() * (1 - Math.min(1, k * 2.5)) };
  });
  const soft = (k: number) => { 'worklet'; return k * k * (3 - 2 * k); };
  // Bulk жартылай мөлдір: астындағы сұр қабат түсті қабат толғанша бірге сөнеді, әйтпесе жасылы күңгірт көрінеді.
  const grey = useAnimatedStyle(() => { const k = onK(sel.get(), prevSel.get(), selT.get()); return { opacity: Math.min(1, k * 2.5) * (1 - soft(k)) }; });
  const full = useAnimatedStyle(() => ({ opacity: soft(onK(sel.get(), prevSel.get(), selT.get())) }));
  const art = TAB_GLYPH[name];
  return (
    <Animated.View style={[{ width: ICON, height: ICON }, move]}>
      <Animated.View style={[StyleSheet.absoluteFill, line]}><Glyph name={art.linear} size={ICON} color={ink3} /></Animated.View>
      <Animated.View style={[StyleSheet.absoluteFill, lineInk]}><Glyph name={art.linear} size={ICON} color={ink} /></Animated.View>
      <Animated.View style={[StyleSheet.absoluteFill, grey]}><Glyph name={art[on]} size={ICON} color={ink3} /></Animated.View>
      <Animated.View style={[StyleSheet.absoluteFill, full]}><Glyph name={art[on]} size={ICON} color={ink} /></Animated.View>
    </Animated.View>
  );
}

const s = StyleSheet.create({
  wrap: { position: 'absolute', left: 0, right: 0, bottom: 0, alignItems: 'center' },
  capsule: { height: TAB_BAR_HEIGHT, flexDirection: 'row', alignItems: 'center', paddingHorizontal: PAD },
  pill: { position: 'absolute', left: 0, top: (TAB_BAR_HEIGHT - PILL_H) / 2, height: PILL_H, borderRadius: PILL_H / 2 },
  tab: { height: TAB_H, alignItems: 'center', justifyContent: 'center' },
  beta: { position: 'absolute', left: '50%', marginLeft: 9, top: -2 },
  tipAnchor: { position: 'absolute', left: 0, right: 0, bottom: TAB_BAR_HEIGHT + 12, height: 32 },
  measure: { position: 'absolute', left: 0, top: 0, opacity: 0, flexDirection: 'row', width: 400 },
  bubble: { position: 'absolute', left: 0, top: 0, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
});
