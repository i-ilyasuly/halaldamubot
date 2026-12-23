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
  const { c, scheme } = useTheme();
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

  // Claude-тағыдай: бос кезде бір қатарлы «таблетка», жаза бастағанда мәтін үстіде, түймелер астында.
  // TextInput екі күйде де сол орнында қалады (пернетақта жабылмасын) — тек шегіністері ауысады.
  const stacked = value.length > 0 || !!hasAttachment;
  const circle = { width: 36, height: 36, borderRadius: 18, alignItems: 'center' as const, justifyContent: 'center' as const };
  return (
    <View
      style={{
        borderRadius: stacked ? 24 : 28, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: scheme === 'dark' ? c.bgSurface : c.bgBase,
        shadowColor: '#000', shadowOpacity: 0.07, shadowRadius: 12, shadowOffset: { width: 0, height: 4 }, elevation: 3,
      }}
    >
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={c.textTertiary}
        multiline
        numberOfLines={Platform.OS === 'web' ? 1 : undefined}
        submitBehavior="newline"
        selectionColor={c.textTertiary}
        style={{ ...type.chat, lineHeight: LINE, color: c.textPrimary, paddingVertical: 7, paddingHorizontal: 0, minHeight: 36, maxHeight: LINE * MAX_LINES + 14, textAlignVertical: 'center', outlineStyle: 'none' as never,
          ...(stacked ? { marginLeft: 17, marginRight: 17, marginTop: 8, marginBottom: 50 } : { marginLeft: 56, marginRight: 98, marginVertical: 9 }) }}
      />
      <Pressable onPress={onPlus} accessibilityRole="button" accessibilityLabel="plus" style={({ pressed }) => ({ ...circle, position: 'absolute', left: 9, bottom: 9, backgroundColor: pressed ? c.borderDefault : c.bgSurface2 })}>
        <Animated.View style={plusStyle}><Icon name="plus" color={c.iconPlus} size={21} /></Animated.View>
      </Pressable>
      <View style={{ position: 'absolute', right: 9, bottom: 9, flexDirection: 'row', gap: 8 }}>
        {!busy ? (
          <Pressable onPress={onMic} hitSlop={6} accessibilityRole="button" accessibilityLabel="mic"
            style={{ ...circle, backgroundColor: listening ? c.feedbackNegative : c.bgSurface2 }}>
            <Icon name="mic" color={listening ? '#ffffff' : c.iconPlus} size={20} />
          </Pressable>
        ) : null}
        <Pressable onPress={busy ? onStop : onSend} accessibilityRole="button" accessibilityLabel="send" style={({ pressed }) => ({ transform: [{ scale: pressed ? 0.88 : 1 }] })}>
          <Animated.View style={[circle, sendStyle]}>
            <Icon name={busy ? 'stop' : 'arrowup'} color={active ? c.textOnBrand : c.iconSend} />
          </Animated.View>
        </Pressable>
      </View>
    </View>
  );
}
