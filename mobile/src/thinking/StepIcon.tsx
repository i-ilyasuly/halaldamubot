import React from 'react';
import { View } from 'react-native';
import Animated, { SharedValue, useAnimatedStyle } from 'react-native-reanimated';
import Svg, { Defs, Path, RadialGradient, Rect, Stop } from 'react-native-svg';
import { GLYPHS, Layer, THINK_GLYPH, ThinkKind } from '../theme/glyphs';
import { show } from '../theme/motion';
import type { ColorScheme } from '../theme/tokens';
import { COLOR } from './model';

// Әр қадамның өз иконкасы мен қимылы. Үш түс кезектеседі, сондықтан бірінен кейін бірі келетін
// екі қадам көбіне әртүрлі түсте болады: ойлану сары, база жасыл, тауар сары, қара тізім сары, пәтуа көк, қоспа көк, сайттар көк, орындар жасыл, сурет көк, штрихкод сары, байланыс жасыл, сертификат жасыл, жазу көк.
const BLUE = 0, GREEN = 1, YELLOW = 2;
const PLAN: Record<ThinkKind, { hue: number; move: 'glow' | 'wave' | 'scan' | 'blink' | 'listen' | 'vision' }> = {
  think: { hue: YELLOW, move: 'glow' },
  listen: { hue: GREEN, move: 'listen' },
  base: { hue: GREEN, move: 'wave' },
  products: { hue: YELLOW, move: 'wave' },
  blacklist: { hue: YELLOW, move: 'wave' },
  fatwa: { hue: BLUE, move: 'wave' },
  additive: { hue: BLUE, move: 'wave' },
  web: { hue: BLUE, move: 'scan' },
  places: { hue: GREEN, move: 'wave' },
  photo: { hue: BLUE, move: 'vision' },
  barcode: { hue: YELLOW, move: 'wave' },
  contact: { hue: GREEN, move: 'wave' },
  cert: { hue: GREEN, move: 'wave' },
  write: { hue: BLUE, move: 'wave' },
};
const fill = { position: 'absolute' as const, left: 0, top: 0 };

type Part = { size: number; clock: SharedValue<number>; still: boolean };

function Art({ layers, size, color }: { layers: readonly Layer[]; size: number; color: string }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      {layers.map(([d, o], i) => <Path key={i} d={d} fill={color} fillOpacity={o ?? 1} />)}
    </Svg>
  );
}

// Бөлшектері бірінен соң бірі солып, қайта жанады.
function Wave({ layer, i, size, color, clock, still }: Part & { layer: Layer; i: number; color: string }) {
  const style = useAnimatedStyle(() => ({ opacity: still ? 1 : 0.65 + 0.35 * Math.cos((clock.get() / 1500 - i * 0.12) * 2 * Math.PI) }));
  return <Animated.View style={[fill, style]}><Art layers={[layer]} size={size} color={color} /></Animated.View>;
}

// Құлақ дыбысқа сәл еңкейіп тыңдайды, ал екі дыбыс толқыны сырттан ішке қарай кезекпен соғады.
function Listen({ layers, size, color, clock, still }: Part & { layers: readonly Layer[]; color: string }) {
  const earLayers = layers.slice(0, 2);
  const innerWave = layers[2];
  const outerWave = layers[3];
  const earStyle = useAnimatedStyle(() => {
    if (still) return { transform: [{ rotate: '0deg' }, { scale: 1 }] };
    const phase = (clock.get() / 1900) * 2 * Math.PI;
    return {
      transform: [
        { rotate: `${-2 + Math.sin(phase) * 6}deg` },
        { scale: 0.98 + 0.03 * Math.cos(phase) },
      ],
    };
  });
  const outerStyle = useAnimatedStyle(() => {
    if (still) return { opacity: 0.9, transform: [{ translateX: 0 }] };
    const k = 0.5 + 0.5 * Math.sin((clock.get() / 1150) * 2 * Math.PI);
    return { opacity: 0.2 + 0.8 * k, transform: [{ translateX: (1 - k) * 1.1 }] };
  });
  const innerStyle = useAnimatedStyle(() => {
    if (still) return { opacity: 1, transform: [{ translateX: 0 }] };
    const k = 0.5 + 0.5 * Math.sin((clock.get() / 1150) * 2 * Math.PI - 0.9);
    return { opacity: 0.28 + 0.72 * k, transform: [{ translateX: (1 - k) * 0.7 }] };
  });
  return (
    <>
      <Animated.View style={[fill, earStyle]}><Art layers={earLayers} size={size} color={color} /></Animated.View>
      {innerWave ? <Animated.View style={[fill, innerStyle]}><Art layers={[innerWave]} size={size} color={color} /></Animated.View> : null}
      {outerWave ? <Animated.View style={[fill, outerStyle]}><Art layers={[outerWave]} size={size} color={color} /></Animated.View> : null}
    </>
  );
}

// Machine Vision (сурет тану): бұрыш жақтауы фокусталып тыныстайды, көз жұмсақ жыпылықтайды, қарашық оңға-солға шолып оқиды.
function Vision({ layers, size, color, clock, still }: Part & { layers: readonly Layer[]; color: string }) {
  const frameLayer = layers[0];
  const eyeLayer = layers[1];
  const pupilLayer = layers[2];
  const frameStyle = useAnimatedStyle(() => {
    if (still) return { transform: [{ scale: 1 }], opacity: 1 };
    const pulse = 0.5 + 0.5 * Math.sin((clock.get() / 1700) * 2 * Math.PI);
    return {
      transform: [{ scale: 0.93 + 0.08 * pulse }],
      opacity: 0.82 + 0.18 * pulse,
    };
  });
  const eyeStyle = useAnimatedStyle(() => {
    if (still) return { transform: [{ scaleY: 1 }] };
    const cycle = (clock.get() % 2600) / 2600;
    const blink = Math.max(0, 1 - Math.abs(cycle - 0.82) / 0.065);
    return { transform: [{ scaleY: 1 - 0.86 * blink }] };
  });
  const pupilStyle = useAnimatedStyle(() => {
    if (still) return { transform: [{ translateX: 0 }, { scale: 1 }], opacity: 1 };
    const cycle = (clock.get() % 2600) / 2600;
    const blink = Math.max(0, 1 - Math.abs(cycle - 0.82) / 0.065);
    const gaze = Math.sin((clock.get() / 1800) * 2 * Math.PI) * (size * 0.055);
    return {
      transform: [{ translateX: gaze }, { scale: 1 - 0.35 * blink }],
      opacity: 1 - 0.85 * blink,
    };
  });
  return (
    <>
      {frameLayer ? <Animated.View style={[fill, frameStyle]}><Art layers={[frameLayer]} size={size} color={color} /></Animated.View> : null}
      {eyeLayer ? <Animated.View style={[fill, eyeStyle]}><Art layers={[eyeLayer]} size={size} color={color} /></Animated.View> : null}
      {pupilLayer ? <Animated.View style={[fill, pupilStyle]}><Art layers={[pupilLayer]} size={size} color={color} /></Animated.View> : null}
    </>
  );
}

// Шамның артындағы жылы жарық.
function Glow({ size, clock, still }: Part) {
  const lampId = React.useId();
  const wide = size * 1.5;
  const style = useAnimatedStyle(() => {
    const k = still ? 0.7 : 0.5 + 0.5 * Math.cos((clock.get() / 1500) * 2 * Math.PI);
    return { opacity: 0.15 + 0.85 * k, transform: [{ scale: 0.72 + 0.28 * k }] };
  });
  return (
    <Animated.View style={[{ position: 'absolute', left: (size - wide) / 2, top: (size - wide) / 2 }, style]}>
      <Svg width={wide} height={wide}>
        <Defs><RadialGradient id={lampId} cx="50%" cy="50%" r="50%"><Stop offset="0" stopColor="#ffcf4d" stopOpacity={0.7} /><Stop offset="1" stopColor="#ffcf4d" stopOpacity={0} /></RadialGradient></Defs>
        <Rect width={wide} height={wide} fill={`url(#${lampId})`} />
      </Svg>
    </Animated.View>
  );
}

// Телескоптың дүрбісі аяғында тұрып аспанды шолады (қабаттары: дүрбісі толық, аяғы ашық); көз екі секундта бір жыпылықтайды.
function Moving({ kind, size, clock, still, children }: Part & { kind: 'scan' | 'blink'; children: React.ReactNode }) {
  const style = useAnimatedStyle(() => {
    if (still) return { transform: [{ rotate: '0deg' }, { scaleY: 1 }] };
    if (kind === 'scan') return { transform: [{ rotate: `${Math.sin((clock.get() / 2600) * 2 * Math.PI) * 13}deg` }, { scaleY: 1 }] };
    const t = (clock.get() % 2200) / 2200;
    return { transform: [{ rotate: '0deg' }, { scaleY: 1 - 0.9 * Math.max(0, 1 - Math.abs(t - 0.5) / 0.08) }] };
  });
  return <Animated.View style={style}>{children}</Animated.View>;
}

/** Тұманды лентадағы алдыңғы (өтіп кеткен) қадамның тыныш, анимациясыз иконкасы. */
export const MutedStepIcon = React.memo(function MutedStepIcon({ kind, size, color }: { kind: ThinkKind; size: number; color: string }) {
  const layers = GLYPHS[THINK_GLYPH[kind] ?? THINK_GLYPH.think];
  return <Art layers={layers} size={size} color={color} />;
});

/** Ойлану қадамының иконкасы. Қадам ауысқанда жаңасы жұмсақ шығады. */
export const StepIcon = React.memo(function StepIcon({ kind, scheme, size, clock, still }: Part & { kind: ThinkKind; scheme: ColorScheme }) {
  const entry = PLAN[kind] ?? PLAN.think;
  const { hue, move } = entry, color = COLOR[scheme].light[hue], layers = GLYPHS[THINK_GLYPH[kind] ?? THINK_GLYPH.think];
  const part = { size, clock, still };
  return (
    <Animated.View key={kind} entering={show} style={{ width: size, height: size }}>
      {move === 'glow' ? <><Glow {...part} /><View style={fill}><Art layers={layers} size={size} color={color} /></View></> : null}
      {move === 'listen' ? <Listen layers={layers} color={color} {...part} /> : null}
      {move === 'vision' ? <Vision layers={layers} color={color} {...part} /> : null}
      {move === 'wave' ? layers.map((l, i) => <Wave key={i} layer={l} i={i} color={color} {...part} />) : null}
      {move === 'blink' ? <Moving kind={move} {...part}><Art layers={layers} size={size} color={color} /></Moving> : null}
      {move === 'scan' ? (
        <>
          <Art layers={layers.filter(([, o]) => o !== undefined)} size={size} color={color} />
          <View style={fill}><Moving kind={move} {...part}><Art layers={layers.filter(([, o]) => o === undefined)} size={size} color={color} /></Moving></View>
        </>
      ) : null}
    </Animated.View>
  );
});
