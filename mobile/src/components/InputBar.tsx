import React, { ComponentRef, Ref, useEffect } from 'react';
import { Platform, Pressable, TextInput, View } from 'react-native';
import Animated, { Easing, interpolateColor, SharedValue, useAnimatedStyle, useSharedValue, withDelay, withTiming } from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { dimmed, EASE, QUICK, show } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { Icon } from './Icon';
import { VoiceBars } from './VoiceBars';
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
  level?: SharedValue<number>; // дауыстың қаттылығы, 0…1
  inputRef?: Ref<ComponentRef<typeof TextInput>>;
  shed?: { key: number; h: number }; // жіберілгенде жолақ осынша биіктіктен жұмсақ түседі
};

const LINE = 22, MAX_LINES = 6;
/** Жазылған мәтіннің жолақтың сол жақ жоғарғы бұрышынан қашықтығы (екі қабатты күйде). */
export const TEXT_AT = { x: 1 + 17, y: 1 + 8 + 7 } as const;

// Жолақтың фоны. Мазмұны бірден жаңа биіктігіне көшеді, ал фонның үстіңгі шеті соңынан жұмсақ түседі.
function Frame({ from, radius }: { from: number; radius: number }) {
  const { c, scheme } = useTheme();
  const rest = useSharedValue(from);
  useEffect(() => { if (from) rest.set(withDelay(63, withTiming(0, { duration: 220, easing: Easing.out(Easing.exp) }))); }, [from, rest]);
  const st = useAnimatedStyle(() => ({ top: -rest.get() }));
  return (
    <Animated.View style={[{ position: 'absolute', left: 0, right: 0, bottom: 0, borderRadius: radius, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: scheme === 'dark' ? c.bgSurface : c.bgBase,
      boxShadow: SHADOW.bar }, st]} />
  );
}

// Жазу жолағы мәтінмен бірге өседі (6 жолға дейін); Enter — жаңа жол, жіберу тек батырмамен.
export function InputBar({ value, onChangeText, placeholder, busy, onSend, onStop, onPlus, plusOpen, onMic, hasAttachment, listening, level, inputRef, shed }: Props) {
  const { c } = useTheme();
  const hasText = value.trim().length > 0 || !!hasAttachment;
  const active = busy || hasText;

  // «+» пен «×»: 45° жеңіл бұрылыс, серіппесіз.
  const turn = useSharedValue(0);
  useEffect(() => { turn.set(withTiming(plusOpen ? 1 : 0, { duration: QUICK, easing: EASE })); }, [plusOpen, turn]);
  const plusStyle = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get() * 45}deg` }] }));

  const lit = useSharedValue(active ? 1 : 0);
  useEffect(() => { lit.set(withTiming(active ? 1 : 0, { duration: QUICK })); }, [active, lit]);
  const off = c.bgSurface2, on = c.brandPrimary;
  const sendStyle = useAnimatedStyle(() => ({ backgroundColor: interpolateColor(lit.get(), [0, 1], [off, on]) }), [off, on]);

  // Claude-тағыдай: бос кезде бір қатарлы «таблетка», жаза бастағанда мәтін үстіде, түймелер астында.
  // TextInput екі күйде де сол орнында қалады (пернетақта жабылмасын) — тек шегіністері ауысады.
  const stacked = value.length > 0 || !!hasAttachment;
  const circle = { width: 36, height: 36, borderRadius: 18, alignItems: 'center' as const, justifyContent: 'center' as const };
  return (
    <View>
      <Frame key={shed?.key ?? 0} from={shed?.h ?? 0} radius={stacked ? 24 : 28} />
      <View style={{ margin: 1 }}>
      <TextInput
        ref={inputRef}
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
            style={({ pressed }) => ({ ...circle, backgroundColor: listening ? c.brandPrimary : c.bgSurface2, opacity: dimmed(pressed) })}>
            <VoiceBars on={!!listening} level={level} color={listening ? c.textOnBrand : c.iconPlus} />
          </Pressable>
        ) : null}
        <Pressable onPress={busy ? onStop : onSend} accessibilityRole="button" accessibilityLabel="send" style={({ pressed }) => ({ opacity: dimmed(pressed) })}>
          <Animated.View style={[circle, sendStyle]}>
            <Animated.View key={busy ? 'stop' : 'send'} entering={show}><Icon name={busy ? 'stop' : 'arrowup'} color={active ? c.textOnBrand : c.iconSend} /></Animated.View>
          </Animated.View>
        </Pressable>
      </View>
      </View>
    </View>
  );
}
