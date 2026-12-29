import React from 'react';
import { View } from 'react-native';
import Animated, { SharedValue, useAnimatedStyle } from 'react-native-reanimated';
import Svg, { Defs, Path, RadialGradient, Rect, Stop } from 'react-native-svg';
import { GLYPHS, Layer, THINK_GLYPH, ThinkKind } from '../theme/glyphs';
import { show } from '../theme/motion';
import type { ColorScheme } from '../theme/tokens';
import { COLOR } from './model';

// Әр қадамның өз иконкасы мен қимылы (Патша таңдаған, 2026-12-29). Үш түс кезектеседі, сондықтан бірінен кейін бірі келетін
// екі қадам ешқашан бір түсті болмайды: ойлану сары, база жасыл, сайттар көк, орындар жасыл, сурет көк, штрихкод сары.
const BLUE = 0, GREEN = 1, YELLOW = 2;
const PLAN: Record<ThinkKind, { hue: number; move: 'glow' | 'wave' | 'orbit' | 'blink' }> = {
  think: { hue: YELLOW, move: 'glow' },
  base: { hue: GREEN, move: 'wave' },
  web: { hue: BLUE, move: 'orbit' },
  places: { hue: GREEN, move: 'wave' },
  photo: { hue: BLUE, move: 'blink' },
  barcode: { hue: YELLOW, move: 'wave' },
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

// Шамның артындағы жылы жарық.
function Glow({ size, clock, still }: Part) {
  const wide = size * 1.5;
  const style = useAnimatedStyle(() => {
    const k = still ? 0.7 : 0.5 + 0.5 * Math.cos((clock.get() / 1500) * 2 * Math.PI);
    return { opacity: 0.15 + 0.85 * k, transform: [{ scale: 0.72 + 0.28 * k }] };
  });
  return (
    <Animated.View style={[{ position: 'absolute', left: (size - wide) / 2, top: (size - wide) / 2 }, style]}>
      <Svg width={wide} height={wide}>
        <Defs><RadialGradient id="lamp" cx="50%" cy="50%" r="50%"><Stop offset="0" stopColor="#ffcf4d" stopOpacity={0.7} /><Stop offset="1" stopColor="#ffcf4d" stopOpacity={0} /></RadialGradient></Defs>
        <Rect width={wide} height={wide} fill="url(#lamp)" />
      </Svg>
    </Animated.View>
  );
}

// Ұлғайтқыш шеңбер бойымен іздейді; көз екі секундта бір жыпылықтайды.
function Moving({ kind, size, clock, still, children }: Part & { kind: 'orbit' | 'blink'; children: React.ReactNode }) {
  const style = useAnimatedStyle(() => {
    if (still) return { transform: [{ translateX: 0 }, { translateY: 0 }, { scaleY: 1 }] };
    if (kind === 'orbit') {
      const a = (clock.get() / 1800) * 2 * Math.PI;
      return { transform: [{ translateX: Math.cos(a) * size * 0.09 }, { translateY: Math.sin(a) * size * 0.09 }, { scaleY: 1 }] };
    }
    const t = (clock.get() % 2200) / 2200;
    return { transform: [{ translateX: 0 }, { translateY: 0 }, { scaleY: 1 - 0.9 * Math.max(0, 1 - Math.abs(t - 0.5) / 0.08) }] };
  });
  return <Animated.View style={style}>{children}</Animated.View>;
}

/** Ойлану қадамының иконкасы. Қадам ауысқанда жаңасы жұмсақ шығады. */
export const StepIcon = React.memo(function StepIcon({ kind, scheme, size, clock, still }: Part & { kind: ThinkKind; scheme: ColorScheme }) {
  const { hue, move } = PLAN[kind], color = COLOR[scheme].light[hue], layers = GLYPHS[THINK_GLYPH[kind]];
  const part = { size, clock, still };
  return (
    <Animated.View key={kind} entering={show} style={{ width: size, height: size }}>
      {move === 'glow' ? <><Glow {...part} /><View style={fill}><Art layers={layers} size={size} color={color} /></View></> : null}
      {move === 'wave' ? layers.map((l, i) => <Wave key={i} layer={l} i={i} color={color} {...part} />) : null}
      {move === 'orbit' || move === 'blink' ? <Moving kind={move} {...part}><Art layers={layers} size={size} color={color} /></Moving> : null}
    </Animated.View>
  );
});
