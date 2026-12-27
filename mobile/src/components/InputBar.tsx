import React, { ComponentRef, Ref, useEffect } from 'react';
import { Platform, Pressable, TextInput, useWindowDimensions, View } from 'react-native';
import Animated, { Easing, SharedValue, useAnimatedStyle, useSharedValue, withDelay, withTiming } from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { warmUp } from '../api/client';
import { dimmed, EASE, QUICK } from '../theme/motion';
import { Appear } from './FadeIn';
import { SHADOW } from '../theme/shadow';
import { Icon } from './Icon';
import { VoiceBars } from './VoiceBars';
import { advance } from '../thinking/metrics';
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
const SIDE = { left: 56, right: 98 } as const; // бір қатарлы күйде мәтіннің екі жағындағы түймелер
/** Мәтін түймелердің арасына сыймай қалғанда ғана жолақ екі қабатқа көшеді (Патша, 2026-12-26). */
export function overflows(text: string, screen: number, fontScale: number): boolean {
  if (text.includes('\n')) return true;
  let em = 0;
  for (const ch of text) em += ch.length > 1 ? 1.3 : advance(ch); // эмодзи әріптен кең
  return em * type.chat.fontSize * fontScale > screen - 32 - 2 - SIDE.left - SIDE.right - 4;
}
/** Жазылған мәтіннің жолақтың сол жақ жоғарғы бұрышынан қашықтығы. */
export const textAt = (stacked: boolean) => (stacked ? { x: 1 + 17, y: 1 + 8 + 7 } : { x: 1 + SIDE.left, y: 1 + 9 + 7 });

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
  // Жеңіл жасыл фон, қою жасыл белгі (Патша, 2026-12-26); жіберетін ештеңе жоқта белгі бозарып тұрады.
  const sendStyle = useAnimatedStyle(() => ({ opacity: 0.45 + 0.55 * lit.get() }));

  // Мәтін бір қатарға сыйып тұрғанда «таблетка», толғанда мәтін үстіде, түймелер астында.
  // TextInput екі күйде де сол орнында қалады (пернетақта жабылмасын) — тек шегіністері ауысады.
  const { width: screen, fontScale } = useWindowDimensions();
  const stacked = overflows(value, screen, fontScale);
  const circle = { width: 36, height: 36, borderRadius: 18, alignItems: 'center' as const, justifyContent: 'center' as const };
  return (
    <View>
      <Frame key={shed?.key ?? 0} from={shed?.h ?? 0} radius={stacked ? 24 : 28} />
      <View style={{ margin: 1 }}>
      <TextInput
        ref={inputRef}
        value={value}
        onChangeText={onChangeText}
        onFocus={warmUp}
        placeholder={placeholder}
        placeholderTextColor={c.textTertiary}
        multiline
        numberOfLines={Platform.OS === 'web' ? 1 : undefined}
        submitBehavior="newline"
        selectionColor={c.select} cursorColor={c.halalFg} selectionHandleColor={c.halalFg}
        style={{ ...type.chat, lineHeight: LINE, color: c.textPrimary, paddingVertical: 7, paddingHorizontal: 0, minHeight: 36, maxHeight: LINE * MAX_LINES + 14, textAlignVertical: 'center', outlineStyle: 'none' as never,
          ...(stacked ? { marginLeft: 17, marginRight: 17, marginTop: 8, marginBottom: 50 } : { marginLeft: SIDE.left, marginRight: SIDE.right, marginVertical: 9 }) }}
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
          <View style={{ ...circle, backgroundColor: c.halalBg }}>
            <Animated.View style={sendStyle}>
              <Appear key={busy ? 'stop' : 'send'}><Icon name={busy ? 'stop' : 'arrowup'} color={c.halalFg} /></Appear>
            </Animated.View>
          </View>
        </Pressable>
      </View>
      </View>
    </View>
  );
}
