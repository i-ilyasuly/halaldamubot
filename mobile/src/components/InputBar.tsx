import React, { ComponentRef, Ref, useEffect } from 'react';
import { Platform, Pressable, Text, TextInput, useWindowDimensions, View } from 'react-native';
import Animated, {
  Easing,
  SharedValue,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { useTheme } from '../theme/useTheme';
import { warmUp } from '../api/client';
import { dimmed, EASE, QUICK } from '../theme/motion';
import { Appear } from './FadeIn';
import { SHADOW } from '../theme/shadow';
import { Icon } from './Icon';
import { VoiceBars } from './VoiceBars';
import { advance } from '../thinking/metrics';
import { type } from '../theme/type';
import { formatDuration } from '../voice/useVoice';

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
  onCancelRecord?: () => void;
  onFinishRecord?: () => void;
  hasAttachment?: boolean;
  listening?: boolean;
  elapsedMs?: number;
  samples?: number[];
  level?: SharedValue<number>; // дауыстың қаттылығы, 0…1
  inputRef?: Ref<ComponentRef<typeof TextInput>>;
  shed?: { key: number; h: number }; // жіберілгенде жолақ осынша биіктіктен жұмсақ түседі
};

const LINE = 22, MAX_LINES = 6;
const SIDE = { left: 56, right: 56 } as const; // бір қатарлы күйде мәтіннің екі жағындағы түймелер (солда «+», оңда аудио не жіберу)
/** Мәтін түймелердің арасына сыймай қалғанда ғана жолақ екі қабатқа көшеді (Патша, 2026-12-26). */
export function overflows(text: string, screen: number, fontScale: number): boolean {
  if (text.includes('\n')) return true;
  let em = 0;
  for (const ch of text) em += ch.length > 1 ? 1.3 : advance(ch); // эмодзи әріптен кең
  return em * type.chat.fontSize * fontScale > screen - 32 - 2 - SIDE.left - SIDE.right - 4;
}
/** Жазылған мәтіннің жолақтың сол жақ жоғарғы бұрышынан қашықтығы. */
export const textAt = (stacked: boolean) => (stacked ? { x: 1 + 17, y: 1 + 8 + 7 } : { x: 1 + SIDE.left, y: 1 + 9 + 7 });

// Патша жіберген видеодан кадрлап өлшенді (2026-12-29): жолақтың өзі 10 %-дай ғана мөлдір, артындағы мәтіннің жылжығаны әрең
// байқалады; ал мәтін жолаққа FADE dp қалғанда бірте-бірте солып, жолақтың астыңғы шетінде мүлде жоғалады. Бұлдырату жоқ.
/** Мөлдірлігі, түстің соңына жалғанатын он алтылық. */
export const GLASS = 'e6';
const FADE = 42, FOOT = 6; // FOOT — жолақтың астындағы бос орын
/** Мәтінді жолақтың артында солдыратын қабат: бет түсі жоғарыдан төмен қоюланады. height — жолақ тұрған бөліктің биіктігі. */
export function BarFade({ height, bottom }: { height: number; bottom: number }) {
  const { c } = useTheme();
  const { width } = useWindowDimensions();
  const h = height + FADE;
  const at = (dp: number) => Math.min(1, Math.max(0, dp / h));
  return (
    <Svg pointerEvents="none" width={width} height={h} style={{ position: 'absolute', left: 0, bottom }}>
      <Defs>
        <LinearGradient id="barfade" x1="0" y1="0" x2="0" y2="1">
          {([[0, 0], [8, 0.16], [22, 0.28], [FADE, 0.4], [FADE + (height - FOOT) * 0.5, 0.68], [h - FOOT, 0.97], [h, 1]] as const)
            .map(([dp, a], i) => <Stop key={i} offset={at(dp)} stopColor={c.bgBase} stopOpacity={a} />)}
        </LinearGradient>
      </Defs>
      <Rect width={width} height={h} fill="url(#barfade)" />
    </Svg>
  );
}

// Жолақтың фоны. Мазмұны бірден жаңа биіктігіне көшеді, ал фонның үстіңгі шеті соңынан жұмсақ түседі.
function Frame({ from, radius }: { from: number; radius: number }) {
  const { c, scheme } = useTheme();
  const rest = useSharedValue(from);
  useEffect(() => { if (from) rest.set(withDelay(63, withTiming(0, { duration: 220, easing: Easing.out(Easing.exp) }))); }, [from, rest]);
  const st = useAnimatedStyle(() => ({ top: -rest.get() }));
  return (
    <Animated.View style={[{ position: 'absolute', left: 0, right: 0, bottom: 0, borderRadius: radius, backgroundColor: `${scheme === 'dark' ? c.bgSurface : c.bgBase}${GLASS}`,
      boxShadow: SHADOW.bar }, st]} />
  );
}

function RecDot({ color }: { color: string }) {
  const op = useSharedValue(1);
  useEffect(() => {
    op.set(withRepeat(withSequence(withTiming(0.28, { duration: 550 }), withTiming(1, { duration: 550 })), -1, false));
  }, [op]);
  const st = useAnimatedStyle(() => ({ opacity: op.get() }));
  return <Animated.View style={[{ width: 8, height: 8, borderRadius: 4, backgroundColor: color }, st]} />;
}

// Жазу жолағы мәтінмен бірге өседі (6 жолға дейін); Enter — жаңа жол, жіберу тек батырмамен.
export function InputBar({
  value, onChangeText, placeholder, busy, onSend, onStop, onPlus, plusOpen,
  onMic, onCancelRecord, onFinishRecord, hasAttachment, listening, elapsedMs = 0, samples, level, inputRef, shed,
}: Props) {
  const { c } = useTheme();
  const hasText = value.trim().length > 0 || !!hasAttachment;
  const showSend = !!busy || hasText;
  const showMic = !busy && !hasText;

  // «+» пен «×»: 45° жеңіл бұрылыс, серіппесіз.
  const turn = useSharedValue(0);
  useEffect(() => { turn.set(withTiming(plusOpen ? 1 : 0, { duration: QUICK, easing: EASE })); }, [plusOpen, turn]);
  const plusStyle = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get() * 45}deg` }] }));

  // Мәтін бір қатарға сыйып тұрғанда «таблетка», толғанда мәтін үстіде, түймелер астында.
  // TextInput екі күйде де сол орнында қалады (пернетақта жабылмасын) — тек шегіністері ауысады.
  const { width: screen, fontScale } = useWindowDimensions();
  const stacked = !listening && overflows(value, screen, fontScale);
  const circle = { width: 36, height: 36, borderRadius: 18, alignItems: 'center' as const, justifyContent: 'center' as const };

  if (listening) {
    const wave = samples && samples.length ? samples : Array(24).fill(0.18);
    return (
      <View>
        <Frame key="rec" from={0} radius={28} />
        <View style={{ margin: 1, height: 54, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 9, gap: 10 }}>
          <Pressable
            onPress={onCancelRecord}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="cancel-record"
            style={({ pressed }) => ({ ...circle, backgroundColor: pressed ? c.borderDefault : c.bgSurface2 })}
          >
            <Icon name="trash" color={c.haramIcon} size={18} />
          </Pressable>

          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, minWidth: 48 }}>
            <RecDot color={c.haramIcon} />
            <Text style={{ ...type.labelStrong, fontSize: 13.5, color: c.textPrimary, fontVariant: ['tabular-nums'] }}>
              {formatDuration(elapsedMs)}
            </Text>
          </View>

          <View style={{ flex: 1, height: 28, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 2, paddingHorizontal: 2 }}>
            {wave.map((lv, idx) => (
              <View
                key={idx}
                style={{
                  width: 3,
                  height: Math.max(4, Math.round(4 + lv * 22)),
                  borderRadius: 1.5,
                  backgroundColor: c.brandPrimary,
                  opacity: 0.45 + 0.55 * lv,
                }}
              />
            ))}
          </View>

          <Pressable
            onPress={onFinishRecord ?? onMic}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="send-voice"
            style={({ pressed }) => ({ ...circle, backgroundColor: c.brandPrimary, opacity: dimmed(pressed) })}
          >
            <Icon name="arrowup" color={c.textOnBrand} size={18} />
          </Pressable>
        </View>
      </View>
    );
  }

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
        selectionColor={c.select} cursorColor={c.brandSoftFg} selectionHandleColor={c.brandSoftFg}
        style={{ ...type.chat, lineHeight: LINE, color: c.textPrimary, paddingVertical: 7, paddingHorizontal: 0, minHeight: 36, maxHeight: LINE * MAX_LINES + 14, textAlignVertical: 'center', outlineStyle: 'none' as never,
          ...(stacked ? { marginLeft: 17, marginRight: 17, marginTop: 8, marginBottom: 50 } : { marginLeft: SIDE.left, marginRight: SIDE.right, marginVertical: 9 }) }}
      />
      <Pressable onPress={onPlus} accessibilityRole="button" accessibilityLabel="plus" style={({ pressed }) => ({ ...circle, position: 'absolute', left: 9, bottom: 9, backgroundColor: pressed ? c.borderDefault : c.bgSurface2 })}>
        <Animated.View style={plusStyle}><Icon name="plus" color={c.iconPlus} size={21} /></Animated.View>
      </Pressable>
      <View style={{ position: 'absolute', right: 9, bottom: 9, flexDirection: 'row', gap: 8 }}>
        {showMic ? (
          <Appear key="mic">
            <Pressable onPress={onMic} hitSlop={6} accessibilityRole="button" accessibilityLabel="mic"
              style={({ pressed }) => ({ ...circle, backgroundColor: c.bgSurface2, opacity: dimmed(pressed) })}>
              <VoiceBars on={false} level={level} color={c.iconPlus} />
            </Pressable>
          </Appear>
        ) : null}
        {showSend ? (
          <Pressable onPress={busy ? onStop : onSend} accessibilityRole="button" accessibilityLabel={busy ? 'stop' : 'send'} style={({ pressed }) => ({ opacity: dimmed(pressed) })}>
            <View style={{ ...circle, backgroundColor: c.brandSoft }}>
              <Appear key={busy ? 'stop' : 'send'}><Icon name={busy ? 'stop' : 'arrowup'} color={c.brandSoftFg} /></Appear>
            </View>
          </Pressable>
        ) : null}
      </View>
      </View>
    </View>
  );
}
