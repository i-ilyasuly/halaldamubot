import React, { useCallback, useId, useMemo } from 'react';
import { PixelRatio, Platform, Text, useWindowDimensions, View } from 'react-native';
import Animated, { FrameInfo, Keyframe, SharedValue, useAnimatedStyle, useDerivedValue, useFrameCallback, useReducedMotion, useSharedValue } from 'react-native-reanimated';
import Svg, { Defs, G, LinearGradient, Mask, Rect, Stop, Text as SvgText } from 'react-native-svg';
import type { BusyStep } from '../chat/store';
import { font } from '../theme/fonts';
import type { ThinkKind } from '../theme/glyphs';
import { EASE } from '../theme/motion';
import { useTheme } from '../theme/useTheme';
import { ASCENT, DESCENT } from './metrics';
import { bandCenter, bandLevel, COLOR, EM, Glyph, hueAt, hueStops, Line, measure } from './model';
import { MutedStepIcon, StepIcon } from './StepIcon';

const fill = { position: 'absolute' as const, left: 0, top: 0 };

// Тұманды тік лентаның байсалды қимылы (Ш-025 + motion.ts ережесі: серіппесіз, жұмсақ 6 dp көтерілу).
const reelActiveIn = new Keyframe({
  0: { opacity: 0, transform: [{ translateY: 6 }] },
  100: { opacity: 1, transform: [{ translateY: 0 }], easing: EASE },
}).duration(220);

const reelPrevIn = new Keyframe({
  0: { opacity: 0.85, transform: [{ translateY: 6 }] },
  100: { opacity: 0.46, transform: [{ translateY: 0 }], easing: EASE },
}).duration(240);

const reelGhostIn = new Keyframe({
  0: { opacity: 0.42, transform: [{ translateY: 5 }] },
  100: { opacity: 0.18, transform: [{ translateY: 0 }], easing: EASE },
}).duration(240);

// Бұлдыр жарық: Android көлеңке радиусын экран пикселімен алады (sigma = 0.57735·r + 0.5), басқалары dp-мен (sigma = r / 2).
function glowRadius(sigma: number) {
  return Platform.OS === 'android' ? (PixelRatio.getPixelSizeForLayoutSize(sigma) - 0.5) / 0.57735 : sigma * 2;
}

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(',');

// Бір әріптің жарығы, өз түсінде. Әріптің өзі көрінбейді, тек көлеңкесі; күші сәуле жақындаған сайын артады.
function Glow({ g, em, baseline, center, color, power }: { g: Glyph; em: number; baseline: number; center: SharedValue<number>; color: string; power: number }) {
  const ink = rgb(color);
  const mid = g.x + g.w / 2;
  const style = useAnimatedStyle(() => ({ opacity: bandLevel(mid, center.get()) }));
  const sigma = EM.glowSigma * em;
  const pad = Math.ceil(sigma * 3);
  const line = Math.round(em * 1.25);
  // Жазу сызығы қатардың үстінен осынша төмен (қаріптің өз биіктіктерінен).
  const base = (line + (ASCENT - DESCENT) * em) / 2;
  return (
    <Animated.View pointerEvents="none" style={[{ position: 'absolute', left: g.x * em - pad, top: baseline - base - pad, width: g.w * em + 2 * pad, height: line + 2 * pad }, style]}>
      <Text allowFontScaling={false} numberOfLines={1} ellipsizeMode="clip"
        style={{ width: g.w * em + 2 * pad, height: line + 2 * pad, paddingTop: pad, textAlign: 'center', includeFontPadding: false, fontFamily: font.medium, fontSize: em, lineHeight: line,
          color: `rgba(${ink},0.01)`, textShadowColor: `rgba(${ink},${power})`, textShadowOffset: { width: 0, height: 0 }, textShadowRadius: glowRadius(sigma) }}>
        {g.ch}
      </Text>
    </Animated.View>
  );
}

/** light — бір түс не жазудың бойымен ауысатын бірнеше түс. glow — жарықтың күші; берілмесе, түс тек әріптердің ішімен жүреді. */
export type Tone = { text: string; light: string | readonly string[]; glow?: number };

/** Жарық жүгіретін жазу. center — сәуленің ортасы, осы жазудың басынан em. */
export function ShineText({ line, center, tone: own }: { line: Line; center: SharedValue<number>; tone?: Tone }) {
  const { scheme, c } = useTheme();
  const uid = useId().replace(/\W/g, '');
  const huesId = `hues${uid}`;
  const veilId = `veil${uid}`;
  const tone: Tone = own ?? COLOR[scheme];
  const { em } = line, wide = line.bandWidth, high = line.stripHeight;
  const hues = typeof tone.light === 'string' ? [tone.light, tone.light] : tone.light;
  const stops = hueStops(hues.length, line.textEm), end = stops[stops.length - 1].at;
  const sweep = useAnimatedStyle(() => ({ transform: [{ translateX: (center.get() - EM.bandHalf) * em }] }));
  return (
    <View style={{ width: line.textWidth, height: line.height }}>
      {/* Астында түрлі түсті жолақ тұрады, үстінде — ортасы мөлдір сұр перде. Перде жылжығанда түстер сәуле болып көрінеді. */}
      <View style={{ position: 'absolute', left: 0, top: line.stripTop, width: line.textWidth, height: high, overflow: 'hidden' }}>
        <Svg width={line.textWidth} height={high} style={fill}>
          <Defs>
            <LinearGradient id={huesId} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2={end * em} y2="0">
              {stops.map((s) => <Stop key={s.at} offset={s.at / end} stopColor={hues[s.i]} />)}
            </LinearGradient>
          </Defs>
          <Rect width={line.textWidth} height={high} fill={`url(#${huesId})`} />
        </Svg>
        <Animated.View style={[{ ...fill, width: wide, height: high }, sweep]}>
          <View style={{ position: 'absolute', right: wide - 1, top: 0, width: line.textWidth + wide, height: high, backgroundColor: tone.text }} />
          <Svg width={wide} height={high}>
            <Defs>
              <LinearGradient id={veilId} x1="0" y1="0" x2="1" y2="0">
                <Stop offset="0" stopColor={tone.text} /><Stop offset="0.5" stopColor={tone.text} stopOpacity={0} /><Stop offset="1" stopColor={tone.text} />
              </LinearGradient>
            </Defs>
            <Rect width={wide} height={high} fill={`url(#${veilId})`} />
          </Svg>
          <View style={{ position: 'absolute', left: wide - 1, top: 0, width: line.textWidth + wide, height: high, backgroundColor: tone.text }} />
        </Animated.View>
      </View>
      {/* Маска жарық жолағынан жан-жағынан сәл кең: шетінен сұр сызық көрінбейді. */}
      <Letters glyphs={line.glyphs} em={em} left={-line.bleed} top={line.stripTop - line.bleed} width={line.textWidth + 2 * line.bleed} height={line.stripHeight + 2 * line.bleed} baseline={line.baseline} page={c.bgBase} />
      {tone.glow ? line.glyphs.map((g, i) => (g.ch === ' ' ? null : <Glow key={`${i}${g.ch}`} g={g} em={em} baseline={line.baseline} center={center} color={hues[hueAt(hues.length, g.x + g.w / 2)]} power={tone.glow!} />)) : null}
    </View>
  );
}

/** Сәуленің сағаты, мс. Қозғалыс азайтылған телефонда тоқтап тұрады. */
export function useShineClock() {
  const still = useReducedMotion();
  const clock = useSharedValue(0);
  const began = useSharedValue(0);
  // Функция тұрақты болуы керек: әйтпесе жауап жазылып жатқанда әр қайта салу анимацияны басынан бастар еді.
  const tick = useCallback((f: FrameInfo) => {
    'worklet';
    if (!began.get()) began.set(f.timestamp);
    clock.set(f.timestamp - began.get());
  }, [began, clock]);
  useFrameCallback(tick, !still);
  return { clock, still };
}

/** Тұманды тік лентадағы жоғары қарай еріп бара жатқан алдыңғы қадам жолы (өз иконкасымен). */
const FadedRow = React.memo(function FadedRow({
  step, slotWidth, gap, fontSize, opacity, ghost, still, color,
}: {
  step: BusyStep; slotWidth: number; gap: number; fontSize: number; opacity: number; ghost?: boolean; still: boolean; color: string;
}) {
  const iconSize = Math.round(ghost ? slotWidth * 0.68 : slotWidth * 0.74);
  const rowHeight = Math.round(ghost ? fontSize * 1.35 : fontSize * 1.48);
  return (
    <Animated.View
      key={step.id}
      entering={still ? undefined : ghost ? reelGhostIn : reelPrevIn}
      style={{ flexDirection: 'row', alignItems: 'center', height: rowHeight, opacity }}
    >
      <View style={{ width: slotWidth, alignItems: 'center', justifyContent: 'center' }}>
        <MutedStepIcon kind={step.icon} size={iconSize} color={color} />
      </View>
      <Text
        allowFontScaling={false}
        numberOfLines={1}
        ellipsizeMode="tail"
        style={{ marginLeft: gap, flexShrink: 1, fontFamily: font.regular, fontSize, lineHeight: rowHeight, color }}
      >
        {step.label}
      </Text>
    </Animated.View>
  );
});

/** Тұманды тік лента (Fading Step Reel): алдыңғы қадамдар өз иконкасымен жоғары қарай тұманға ериді,
 *  белсенді қадам 3 түсті сәулемен жарқырайды, ал жауап дайын болғанда компонент толық жоқ болады. */
export const Thinking = React.memo(function Thinking({ label, icon, history }: { label: string; icon: ThinkKind; history?: readonly BusyStep[] }) {
  const { width: screen, fontScale } = useWindowDimensions();
  const { scheme, c } = useTheme();
  const mistId = `mist${useId().replace(/\W/g, '')}`;
  const L = useMemo(() => measure(label, fontScale, screen, PixelRatio.roundToNearestPixel), [label, fontScale, screen]);
  const { icon: size, textEm } = L;
  const { clock, still } = useShineClock();
  // Қозғалыс азайтылған телефонда иконка тұрады, жарық жазудың дәл ортасында.
  const center = useDerivedValue(() => (still ? textEm / 2 : bandCenter(clock.get(), textEm)));

  const trail = history && history.length ? history : [{ id: 0, label, icon }];
  const activeStep = trail[trail.length - 1];
  const prevStep = trail.length >= 2 ? trail[trail.length - 2] : null;
  const ghostStep = trail.length >= 3 ? trail[trail.length - 3] : null;
  const mutedFont = Math.max(11.5, Math.round(L.em * 0.88 * 2) / 2);
  const ghostFont = Math.max(10.5, Math.round(L.em * 0.8 * 2) / 2);
  const mistHeight = ghostStep ? 28 : 14;

  return (
    <View
      accessible
      accessibilityRole="text"
      accessibilityLiveRegion="polite"
      accessibilityLabel={label}
      style={{ alignSelf: 'flex-start', maxWidth: screen - 32 }}
    >
      {prevStep ? (
        <View style={{ position: 'relative', overflow: 'hidden', gap: 2, marginBottom: 3 }}>
          {ghostStep ? (
            <FadedRow key={ghostStep.id} step={ghostStep} slotWidth={size} gap={L.gap} fontSize={ghostFont} opacity={0.18} ghost still={still} color={c.textTertiary} />
          ) : null}
          <FadedRow key={prevStep.id} step={prevStep} slotWidth={size} gap={L.gap} fontSize={mutedFont} opacity={0.46} still={still} color={c.textTertiary} />
          {/* Жоғарғы тұман градиенті: өтіп кеткен қадамдар бет фонына (күндіз ақ, түнде қара) жұмсақ сіңіп жоғалады. */}
          <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, top: 0, height: mistHeight }}>
            <Svg width="100%" height={mistHeight} preserveAspectRatio="none">
              <Defs>
                <LinearGradient id={mistId} x1="0" y1="0" x2="0" y2="1">
                  <Stop offset="0" stopColor={c.bgBase} stopOpacity={0.96} />
                  <Stop offset="0.55" stopColor={c.bgBase} stopOpacity={0.45} />
                  <Stop offset="1" stopColor={c.bgBase} stopOpacity={0} />
                </LinearGradient>
              </Defs>
              <Rect width="100%" height={mistHeight} fill={`url(#${mistId})`} />
            </Svg>
          </View>
        </View>
      ) : null}
      <Animated.View
        key={prevStep ? activeStep.id : 'single'}
        entering={still || !prevStep ? undefined : reelActiveIn}
        style={{ flexDirection: 'row', width: L.width, height: L.height }}
      >
        <View style={{ width: size, height: size, marginTop: L.top }}>
          <StepIcon kind={icon} scheme={scheme} size={size} clock={clock} still={still} />
        </View>
        <View style={{ marginLeft: L.gap }}><ShineText line={L} center={center} /></View>
      </Animated.View>
    </View>
  );
});

// Чат бетінің түсімен бірдей парақ, әріптердің орны тесік: астындағы жарық сол тесіктерден көрінеді.
// Парақтың өзі көрінбейді, бір рет салынады, қозғалмайды.
const Letters = React.memo(function Letters({ glyphs, em, left, top, width, height, baseline, page }: { glyphs: Glyph[]; em: number; left: number; top: number; width: number; height: number; baseline: number; page: string }) {
  const id = `holes${useId().replace(/\W/g, '')}`; // бір бетте бірнеше жазу болса да, әрқайсысының өз маскасы
  return (
    <Svg width={width} height={height} style={{ position: 'absolute', left, top }}>
      <Defs>
        <Mask id={id} maskUnits="userSpaceOnUse" x="0" y="0" width={width} height={height}>
          <Rect width={width} height={height} fill="#ffffff" />
          <G fill="#000000" fontFamily={font.medium} fontSize={em}>
            {glyphs.map((g, i) => (g.ch === ' ' ? null : <SvgText key={i} x={g.x * em - left} y={baseline - top}>{g.ch}</SvgText>))}
          </G>
        </Mask>
      </Defs>
      <Rect width={width} height={height} fill={page} mask={`url(#${id})`} />
    </Svg>
  );
});
