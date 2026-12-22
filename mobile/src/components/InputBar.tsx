import React, { useEffect } from 'react';
import { Platform, Pressable, TextInput, View } from 'react-native';
import Animated, { interpolateColor, useAnimatedStyle, useSharedValue, withSequence, withSpring, withTiming } from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { Icon } from './Icon';
import { type } from '../theme/type';

type Props = {
  value: string;
  onChangeText: (v: string) => void;
  placeholder: string;
  busy?: boolean;          // жауап күтілуде: «Тоқтату» батырмасы
  onSend: () => void;
  onStop?: () => void;
  onPlus?: () => void;
  plusOpen?: boolean;      // «+» қисайып «×» болады
  onMic?: () => void;
  hasAttachment?: boolean;
  listening?: boolean;
};

const SPRING = { damping: 13, stiffness: 240, mass: 0.6 };
const LINE = 22, MAX_LINES = 6;

// Жазу жолағы мәтінмен бірге өседі (6 жолға дейін); Enter — жаңа жол, жіберу тек батырмамен.
export function InputBar({ value, onChangeText, placeholder, busy, onSend, onStop, onPlus, plusOpen, onMic, hasAttachment, listening }: Props) {
  const { c } = useTheme();
  const hasText = value.trim().length > 0 || !!hasAttachment;
  const active = busy || hasText;

  const turn = useSharedValue(0);
  useEffect(() => { turn.set(withSpring(plusOpen ? 1 : 0, SPRING)); }, [plusOpen, turn]);
  const plusStyle = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get() * 135}deg` }] }));

  const lit = useSharedValue(active ? 1 : 0);
  const pop = useSharedValue(1);
  useEffect(() => {
    lit.set(withTiming(active ? 1 : 0, { duration: 180 }));
    if (active) pop.set(withSequence(withTiming(0.8, { duration: 70 }), withSpring(1, SPRING)));
  }, [active, lit, pop]);
  const off = c.bgSurface2, on = c.brandPrimary;
  const sendStyle = useAnimatedStyle(() => ({ backgroundColor: interpolateColor(lit.get(), [0, 1], [off, on]), transform: [{ scale: pop.get() }] }), [off, on]);

  return (
    <View
      style={{
        minHeight: 48, borderRadius: 24, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface,
        flexDirection: 'row', alignItems: 'flex-end', paddingLeft: 6, paddingRight: 7, paddingVertical: 5, gap: 4,
      }}
    >
      <Pressable onPress={onPlus} accessibilityRole="button" accessibilityLabel="plus" style={({ pressed }) => ({ width: 36, height: 36, borderRadius: 999, backgroundColor: pressed ? c.bgSurface2 : 'transparent', alignItems: 'center', justifyContent: 'center' })}>
        <Animated.View style={plusStyle}><Icon name="plus" color={c.iconPlus} size={22} /></Animated.View>
      </Pressable>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={c.textTertiary}
        multiline
        numberOfLines={Platform.OS === 'web' ? 1 : undefined}
        submitBehavior="newline"
        selectionColor={c.textTertiary}
        style={{ flex: 1, minWidth: 0, ...type.chat, lineHeight: LINE, color: c.textPrimary, paddingVertical: 7, paddingHorizontal: 2, minHeight: 36, maxHeight: LINE * MAX_LINES + 14, textAlignVertical: 'center', outlineStyle: 'none' as never }}
      />
      {(!hasText || listening) && !busy ? (
        <Pressable onPress={onMic} hitSlop={8} accessibilityRole="button" accessibilityLabel="mic"
          style={{ width: 34, height: 36, borderRadius: 999, alignItems: 'center', justifyContent: 'center', backgroundColor: listening ? c.feedbackNegative : 'transparent' }}>
          <Icon name="mic" color={listening ? '#ffffff' : c.iconMic} size={22} />
        </Pressable>
      ) : null}
      <Pressable onPress={busy ? onStop : onSend} accessibilityRole="button" accessibilityLabel="send"
        style={({ pressed }) => ({ height: 36, justifyContent: 'center', transform: [{ scale: pressed ? 0.88 : 1 }] })}>
        <Animated.View style={[{ width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center' }, sendStyle]}>
          <Icon name={busy ? 'stop' : 'arrowup'} color={active ? c.textOnBrand : c.iconSend} />
        </Animated.View>
      </Pressable>
    </View>
  );
}
