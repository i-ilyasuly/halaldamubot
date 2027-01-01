import React, { useEffect } from 'react';
import { Text, View } from 'react-native';
import Animated, {
  cancelAnimation,
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Path } from 'react-native-svg';
import { GLYPHS } from '../theme/glyphs';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';

const [CORE, ARC_BL, ARC_TOP, ARC_BR] = GLYPHS.story;

const SIZES = {
  sm: 20,
  md: 28,
  lg: 36,
} as const;

export type LoaderSize = keyof typeof SIZES | number;

/**
 * Қосымшаның барлық жүктелу күйіне арналған бірыңғай стандартты жүктелу анимациясы.
 * Негізі: Iconsax Bulk `essential/story` — сыртқы 3 доғалы сақина бірқалыпты айналады,
 * ал ортасындағы өзегі жұмсақ тыныстап тұрады.
 */
export const AppLoader = React.memo(function AppLoader({
  size = 'md',
  color,
  label,
}: {
  size?: LoaderSize;
  color?: string;
  label?: string;
}) {
  const { c } = useTheme();
  const tint = color ?? c.brandPrimary;
  const px = typeof size === 'number' ? size : SIZES[size];

  const spin = useSharedValue(0);
  const pulse = useSharedValue(0);

  useEffect(() => {
    spin.set(withRepeat(withTiming(360, { duration: 1150, easing: Easing.linear }), -1, false));
    pulse.set(withRepeat(withTiming(1, { duration: 850, easing: Easing.inOut(Easing.sin) }), -1, true));
    return () => {
      cancelAnimation(spin);
      cancelAnimation(pulse);
    };
  }, [spin, pulse]);

  const ringStyle = useAnimatedStyle(() => ({
    transform: [{ rotate: `${spin.get()}deg` }],
  }));

  const coreStyle = useAnimatedStyle(() => {
    const p = pulse.get();
    return {
      opacity: 0.78 + 0.22 * p,
      transform: [{ scale: 0.86 + 0.14 * p }],
    };
  });

  const spinner = (
    <View
      style={{ width: px, height: px }}
      accessibilityRole="progressbar"
      accessibilityLabel={label}
    >
      {/* Сыртқы 3 доға: сатылы мөлдірлік айналу бағытын кіші өлшемде де айқын көрсетеді */}
      <Animated.View style={[{ position: 'absolute', inset: 0 }, ringStyle]}>
        <Svg width={px} height={px} viewBox="0 0 24 24" fill="none">
          <Path d={ARC_TOP[0]} fill={tint} fillOpacity={0.92} />
          <Path d={ARC_BR[0]} fill={tint} fillOpacity={0.56} />
          <Path d={ARC_BL[0]} fill={tint} fillOpacity={0.3} />
        </Svg>
      </Animated.View>
      {/* Ортаңғы өзек: жұмсақ тыныс */}
      <Animated.View style={[{ position: 'absolute', inset: 0 }, coreStyle]}>
        <Svg width={px} height={px} viewBox="0 0 24 24" fill="none">
          <Path d={CORE[0]} fill={tint} fillOpacity={0.42} />
        </Svg>
      </Animated.View>
    </View>
  );

  if (!label) return spinner;
  return (
    <View style={{ alignItems: 'center', justifyContent: 'center', gap: 12 }}>
      {spinner}
      <Text style={{ ...type.label, color: c.textSecondary, textAlign: 'center' }}>{label}</Text>
    </View>
  );
});
