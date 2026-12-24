import React, { useCallback, useMemo } from 'react';
import { PixelRatio, Platform, Text, useWindowDimensions, View } from 'react-native';
import Animated, { FrameInfo, SharedValue, useAnimatedStyle, useDerivedValue, useFrameCallback, useReducedMotion, useSharedValue } from 'react-native-reanimated';
import Svg, { Defs, G, LinearGradient, Mask, Rect, Stop, Text as SvgText } from 'react-native-svg';
import { font } from '../theme/fonts';
import { bandCenter, bandLevel, COLOR, EM, FPS, Glyph, IconKind, pillLayout, SHEET, sheetFrame } from './model';

const ART = { ring: require('../../assets/thinking/ring.png'), walk: require('../../assets/thinking/walk.png') };
const fill = { position: 'absolute' as const, left: 0, top: 0 };

// Нүктелі белгі: дайын кадрлар парағы терезе артында жылжиды, сондықтан телефон әр кадрда бір ғана қозғалыс жасайды.
function DotIcon({ kind, size, clock, on }: { kind: IconKind; size: number; clock: SharedValue<number>; on: boolean }) {
  const { cols, rows } = SHEET[kind];
  const at = useDerivedValue(() => (on ? sheetFrame(kind, clock.get()) : 0)); // жасырын белгі қозғалмайды
  const move = useAnimatedStyle(() => ({
    transform: [{ translateX: -(at.get() % cols) * size }, { translateY: -Math.floor(at.get() / cols) * size }],
  }));
  return (
    <View style={{ ...fill, width: size, height: size, overflow: 'hidden', opacity: on ? 1 : 0 }}>
      <Animated.Image source={ART[kind]} resizeMode="stretch" fadeDuration={0} style={[{ ...fill, width: cols * size, height: rows * size }, move]} />
    </View>
  );
}

// Бұлдыр жарық: Android көлеңке радиусын экран пикселімен алады (sigma = 0.57735·r + 0.5), басқалары dp-мен (sigma = r / 2).
function glowRadius(sigma: number) {
  return Platform.OS === 'android' ? (PixelRatio.getPixelSizeForLayoutSize(sigma) - 0.5) / 0.57735 : sigma * 2;
}

// Бір әріптің қызғылт сары жарығы. Әріптің өзі көрінбейді, тек көлеңкесі; күші сәуле жақындаған сайын артады.
function Glow({ g, em, baseline, center }: { g: Glyph; em: number; baseline: number; center: SharedValue<number> }) {
  const mid = g.x + g.w / 2;
  const style = useAnimatedStyle(() => ({ opacity: bandLevel(mid, center.get()) }));
  const sigma = EM.glowSigma * em;
  const pad = Math.ceil(sigma * 3);
  const line = Math.round(em * 1.25);
  // Inter: жазу сызығы қатар үстінен (line + (0.96875 − 0.2412) em) / 2 төмен.
  const base = (line + 0.72755 * em) / 2;
  return (
    <Animated.View pointerEvents="none" style={[{ position: 'absolute', left: g.x * em - pad, top: baseline - base - pad, width: g.w * em + 2 * pad, height: line + 2 * pad }, style]}>
      <Text allowFontScaling={false} numberOfLines={1} ellipsizeMode="clip"
        style={{ width: g.w * em + 2 * pad, height: line + 2 * pad, paddingTop: pad, textAlign: 'center', includeFontPadding: false, fontFamily: font.medium, fontSize: em, lineHeight: line,
          color: 'rgba(255,132,29,0.01)', textShadowColor: COLOR.glow, textShadowOffset: { width: 0, height: 0 }, textShadowRadius: glowRadius(sigma) }}>
        {g.ch}
      </Text>
    </Animated.View>
  );
}

/** Күту белгісі: қара пилюла, нүктелі белгі және үстімен жарық жүгіретін жазу (Ш-025). */
export const ThinkingPill = React.memo(function ThinkingPill({ label, icon }: { label: string; icon: IconKind }) {
  const { width: screen, fontScale } = useWindowDimensions();
  const still = useReducedMotion();
  const L = useMemo(() => pillLayout(label, fontScale, screen, PixelRatio.roundToNearestPixel), [label, fontScale, screen]);
  const { em, icon: size, textEm } = L;

  const clock = useSharedValue(0);
  const began = useSharedValue(0);
  // Функция тұрақты болуы керек: әйтпесе жауап жазылып жатқанда әр қайта салу анимацияны басынан бастар еді.
  const tick = useCallback((f: FrameInfo) => {
    'worklet';
    if (!began.get()) began.set(f.timestamp);
    clock.set(f.timestamp - began.get());
  }, [began, clock]);
  useFrameCallback(tick, !still);
  // Қозғалыс азайтылған телефонда: сақина орта жолда, жарық жазудың дәл ортасында тұрады.
  const iconClock = useDerivedValue(() => (still ? ((30 + SHEET.ring.frames - SHEET.ring.start) * 1000) / FPS : clock.get()));
  const center = useDerivedValue(() => (still ? textEm / 2 : bandCenter(clock.get(), textEm)));
  const sweep = useAnimatedStyle(() => ({ transform: [{ translateX: (center.get() - EM.bandHalf) * em }] }));

  return (
    <View accessible accessibilityRole="text" accessibilityLiveRegion="polite" accessibilityLabel={label}
      style={{ alignSelf: 'flex-start', flexDirection: 'row', width: L.width, height: L.height, paddingLeft: L.left, marginBottom: 6,
        borderRadius: EM.radius * em, backgroundColor: COLOR.pill, boxShadow: `0px ${EM.shadowY * em}px ${EM.shadowBlur * em}px ${COLOR.shadow}` } as never}>
      <View style={{ width: size, height: size, marginTop: L.top }}>
        <DotIcon kind="ring" size={size} clock={iconClock} on={icon === 'ring'} />
        <DotIcon kind="walk" size={size} clock={iconClock} on={icon === 'walk'} />
      </View>
      <View style={{ width: L.textWidth, height: L.height, marginLeft: L.gap }}>
        <View style={{ position: 'absolute', left: 0, top: L.stripTop, width: L.textWidth, height: L.stripHeight, overflow: 'hidden', backgroundColor: COLOR.text }}>
          <Animated.View style={[{ ...fill, width: L.bandWidth, height: L.stripHeight }, sweep]}>
            <Svg width={L.bandWidth} height={L.stripHeight}>
              <Defs>
                <LinearGradient id="band" x1="0" y1="0" x2="1" y2="0">
                  <Stop offset="0" stopColor={COLOR.text} /><Stop offset="0.5" stopColor={COLOR.light} /><Stop offset="1" stopColor={COLOR.text} />
                </LinearGradient>
              </Defs>
              <Rect width={L.bandWidth} height={L.stripHeight} fill="url(#band)" />
            </Svg>
          </Animated.View>
        </View>
        {/* Маска жарық жолағынан жан-жағынан сәл кең: шетінен сұр сызық көрінбейді. */}
        <Letters glyphs={L.glyphs} em={em} left={-L.bleed} top={L.stripTop - L.bleed} width={L.textWidth + 2 * L.bleed} height={L.stripHeight + 2 * L.bleed} baseline={L.baseline} />
        {L.glyphs.map((g, i) => (g.ch === ' ' ? null : <Glow key={`${i}${g.ch}`} g={g} em={em} baseline={L.baseline} center={center} />))}
      </View>
    </View>
  );
});

// Қара бет, әріптердің орны тесік: астындағы жарық сол тесіктерден көрінеді. Бір рет салынады, қозғалмайды.
const Letters = React.memo(function Letters({ glyphs, em, left, top, width, height, baseline }: { glyphs: Glyph[]; em: number; left: number; top: number; width: number; height: number; baseline: number }) {
  return (
    <Svg width={width} height={height} style={{ position: 'absolute', left, top }}>
      <Defs>
        <Mask id="holes" maskUnits="userSpaceOnUse" x="0" y="0" width={width} height={height}>
          <Rect width={width} height={height} fill="#ffffff" />
          <G fill="#000000" fontFamily={font.medium} fontSize={em}>
            {glyphs.map((g, i) => (g.ch === ' ' ? null : <SvgText key={i} x={g.x * em - left} y={baseline - top}>{g.ch}</SvgText>))}
          </G>
        </Mask>
      </Defs>
      <Rect width={width} height={height} fill={COLOR.pill} mask="url(#holes)" />
    </Svg>
  );
});
