import React from 'react';
import { Animated, Easing, Pressable, Text, View } from 'react-native';
import Svg, { Circle, Defs, LinearGradient, Path, Rect, Stop } from 'react-native-svg';
import { useTheme } from '../theme/useTheme';
import { colors } from '../theme/tokens';
import { STEP_ICONS } from './icons';
import { type } from '../theme/type';

// Figma 112:1991 «Агент құралдары · тізім»: бейдж 24, қатар 24, аралық сызық 2×14, тақырып SemiBold 14.
export type StepKind = 'think' | 'store' | 'barcode' | 'pin';
export type Step = { kind: StepKind; label: string; head?: string; ms?: number; state: 'done' | 'active' | 'pending' };

const TONE = {
  light: {
    think: [colors.light.bgSurface2, colors.light.textPrimary],
    store: [colors.light.halalBg, colors.light.brandPrimary],
    barcode: [colors.light.warnBg, colors.light.warnFg],
    pin: [colors.light.bgSurface2, colors.light.textTertiary],
  },
  dark: {
    think: [colors.dark.bgSurface2, colors.dark.textPrimary],
    store: [colors.dark.halalBg, colors.dark.halalIcon],
    barcode: [colors.dark.warnBg, colors.dark.warnIcon],
    pin: [colors.dark.bgSurface2, colors.dark.textTertiary],
  },
} as const;

export function Badge({ kind, size = 24, spin }: { kind: StepKind; size?: number; spin?: boolean }) {
  const { scheme } = useTheme();
  const [fill, stroke] = TONE[scheme][kind];
  const ic = STEP_ICONS[kind];
  const vb = ic.size === 24 ? '0 0 24 24' : '-5 -5 24 24';
  const rot = React.useRef(new Animated.Value(0)).current;
  React.useEffect(() => {
    if (!spin) return;
    const a = Animated.loop(Animated.timing(rot, { toValue: 1, duration: 900, easing: Easing.linear, useNativeDriver: true }));
    a.start();
    return () => a.stop();
  }, [spin, rot]);
  return (
    <View style={{ width: size, height: size }}>
      <Svg width={size} height={size} viewBox={vb} fill="none">
        <Circle cx={ic.size === 24 ? 12 : 7} cy={ic.size === 24 ? 12 : 7} r={12} fill={fill} />
        {ic.d.map((d, i) => <Path key={i} d={d} stroke={stroke} strokeWidth={ic.sw} strokeLinecap="round" strokeLinejoin="round" />)}
      </Svg>
      {spin ? (
        <Animated.View style={{ position: 'absolute', left: 0, top: 0, transform: [{ rotate: rot.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '360deg'] }) }] }}>
          <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
            <Path d="M12 1.5C14.0767 1.5 16.1068 2.11581 17.8335 3.26957C19.5602 4.42332 20.906 6.0632 21.7007 7.98182C22.4955 9.90045 22.7034 12.0116 22.2982 14.0484" stroke={stroke} strokeWidth={2} strokeLinecap="round" />
          </Svg>
        </Animated.View>
      ) : null}
    </View>
  );
}

function fmt(ms: number) { return `${(ms / 1000).toFixed(1).replace('.', ',')} с`; }

// Жабық тақырып: бейдж + белсенді қадам атауы + көрсеткі; ашылғанда қадамдар тізімі.
export function StepsBlock({ steps, open: openInit = false, width }: { steps: Step[]; open?: boolean; width?: number }) {
  const { c } = useTheme();
  const [open, setOpen] = React.useState(openInit);
  const cur = steps.find((s) => s.state === 'active') ?? steps[steps.length - 1];
  const arrow = (up: boolean) => (
    <Svg width={18} height={18} viewBox="0 0 18 18" fill="none">
      <Path d={up ? 'M13.5 11.25L9 6.75L4.5 11.25' : 'M4.5 6.75L9 11.25L13.5 6.75'} stroke={c.textTertiary} strokeWidth={1.275} strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
  const head = (
    <Pressable onPress={() => setOpen((o) => !o)} accessibilityRole="button" style={{ height: 24, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
      <Badge kind={cur.kind} spin={cur.state === 'active'} />
      <Text style={{ ...type.bodyStrong, color: c.textSecondary }}>{cur.head ?? cur.label}</Text>
      <View style={{ flex: 1 }} />
      {arrow(open)}
    </Pressable>
  );
  if (!open) return <View style={{ width }}>{head}</View>;
  return (
    <View style={{ width, borderRadius: 20, backgroundColor: c.bgSurface, padding: 16 }}>
      {head}
      <View style={{ height: 1, backgroundColor: c.borderDefault, marginTop: 14, marginBottom: 15 }} />
      {steps.map((s, i) => (
        <View key={i}>
          <View style={{ height: 24, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
            {s.state === 'pending' ? <View style={{ opacity: 0.6 }}><Badge kind={s.kind} /></View> : <Badge kind={s.kind} spin={s.state === 'active'} />}
            <Text style={{ flex: 1, ...(s.state === 'active' ? type.bodyStrong : type.body), color: s.state === 'pending' ? c.textTertiary : c.textPrimary }}>{s.label}</Text>
            {s.state === 'done' && s.ms !== undefined ? <Text style={{ ...type.label, color: c.textTertiary }}>{fmt(s.ms)}</Text> : null}
          </View>
          {i < steps.length - 1 ? (
            <Svg width={2} height={14} style={{ marginLeft: 11 }}>
              <Defs><LinearGradient id={`g${i}`} x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor={c.borderStrong} /><Stop offset="1" stopColor={c.brandPrimary} /></LinearGradient></Defs>
              <Rect width={2} height={14} rx={1} fill={`url(#g${i})`} />
            </Svg>
          ) : null}
        </View>
      ))}
    </View>
  );
}
