import React, { ComponentRef, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { ALL_KZ, usePrefs } from '../prefs';
import { tipsStore } from '../chat/tips';
import { AppState, PixelRatio, Pressable, Text, useWindowDimensions, View } from 'react-native';
import { useDerivedValue } from 'react-native-reanimated';
import Svg, { Path, Rect } from 'react-native-svg';
import { dimmed } from '../theme/motion';
import { Appear } from './FadeIn';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { t } from '../i18n';
import { bandCenter, layoutText, shineLine } from '../thinking/model';
import { ShineText, Tone, useShineClock } from '../thinking/Thinking';
import { colors } from '../theme/tokens';
import { WavingHand } from './WavingHand';

// Сұрғылт жазу, ішімен бірыңғай Emerald түс жүреді.
const TONE: Record<'light' | 'dark', Tone> = {
  light: { text: colors.light.textTertiary, light: colors.light.halalIcon },
  dark: { text: colors.dark.textTertiary, light: colors.dark.halalIcon },
};
const HAND = 1.35, GAP = 0.32; // қол белгісі мен арасы, em
const ROW = 44, STEM_X = 19, TURN = 6, NODE_X = 27;

// Iconsax programming/data-2 (Bulk) стиліне бейімделген тармақ: сол жақта негізгі түйін,
// одан жұмсақ (0.37) діңгек пен бұтақтар тарап, әр үлгі мәтін жолының тұсына бір түйін (тамыр) қойылады.
function Arrows({ n, color }: { n: number; color: string }) {
  if (n <= 0) return null;
  const y = (i: number) => ROW * i + ROW / 2;
  const stem = { stroke: color, strokeWidth: 2.2, strokeLinecap: 'round', strokeLinejoin: 'round', fill: 'none', opacity: 0.37 } as const;
  return (
    <Svg width={NODE_X + 12} height={ROW * n}>
      {/* Жоғарғы негізгі түйін (data-2 origin box) */}
      <Rect x={2} y={y(0) - 5} width={11} height={10} rx={3} fill={color} />
      {/* Негізгі көлденең көпір: origin → 1-ші тамыр */}
      <Path {...stem} d={`M13 ${y(0)}H${NODE_X}`} />
      {/* Тік діңгек пен соңғы жолға жұмсақ бұрылыс */}
      {n > 1 ? (
        <Path
          {...stem}
          d={`M${STEM_X} ${y(0)}V${y(n - 1) - TURN}Q${STEM_X} ${y(n - 1)} ${STEM_X + TURN} ${y(n - 1)}H${NODE_X}`}
        />
      ) : null}
      {/* Ортаңғы жолдардың көлденең бұтақтары */}
      {Array.from({ length: Math.max(0, n - 2) }, (_, idx) => (
        <Path key={`b-${idx}`} {...stem} d={`M${STEM_X} ${y(idx + 1)}H${NODE_X}`} />
      ))}
      {/* Әр үлгі мәтін жолының дәл тұсындағы бір тамыр (node) */}
      {Array.from({ length: n }, (_, i) => (
        <Rect key={`n-${i}`} x={NODE_X} y={y(i) - 4.5} width={10} height={9} rx={2.5} fill={color} />
      ))}
    </Svg>
  );
}

// Басылған ұсыныс бірден жіберіледі: көпіршік дәл осы жазудың үстінен ұшып шығады.
function Tip({ text, color, onPick }: { text: string; color: string; onPick: (text: string, at: { x: number; y: number }) => void }) {
  const ref = useRef<ComponentRef<typeof Text>>(null);
  return (
    <Pressable onPress={() => ref.current?.measureInWindow((x, y) => onPick(text, { x, y }))} accessibilityRole="button" style={({ pressed }) => ({ height: ROW, justifyContent: 'center', opacity: dimmed(pressed) })}>
      <Text ref={ref} numberOfLines={1} style={{ ...type.chat, color, alignSelf: 'flex-start' }}>{text}</Text>
    </Pressable>
  );
}

/** Бос чат: ортада сәлемдесу, астында сол жақта сұрақ пен жазу ұсыныстары. Пернетақта ашылса, тек сәлемдесу қалады. */
export function ChatEmpty({ compact, onPick }: { compact: boolean; onPick: (text: string, at: { x: number; y: number }) => void }) {
  const { c, scheme } = useTheme();
  const { width: screen, fontScale } = useWindowDimensions();
  const label = t('chat.greeting');
  const line = useMemo(() => {
    const text = layoutText(label);
    const em = Math.min((compact ? 20 : 30) * Math.min(fontScale, 1.3), (screen - 48) / (text.width + GAP + HAND));
    const round = PixelRatio.roundToNearestPixel;
    return shineLine(text, em, round(em * 1.27), em * 0.98, round);
  }, [label, compact, fontScale, screen]);
  const { clock, still } = useShineClock();
  const center = useDerivedValue(() => (still ? line.textEm / 2 : bandCenter(clock.get(), line.textEm)));
  const { lang, city: prefCity, area } = usePrefs();
  const activeCity = area && area !== ALL_KZ ? area : prefCity;
  // Ұсыныстар бет көзден таса болғанда, жаңа күнделікті ЖИ пакеті келгенде не тіл/қала ауысқанда ауысады.
  const [tips, setTips] = useState(() => tipsStore.nextTips());
  const ctxKey = `${lang}|${activeCity}`;
  const prevCtx = useRef(ctxKey);
  useEffect(() => {
    if (prevCtx.current !== ctxKey) {
      prevCtx.current = ctxKey;
      setTips(tipsStore.nextTips());
      void tipsStore.refresh();
    }
  }, [ctxKey]);
  useEffect(() => tipsStore.subscribe(() => setTips(tipsStore.nextTips())), []);
  useFocusEffect(useCallback(() => () => setTips(tipsStore.nextTips()), []));
  useEffect(() => {
    let wasBg = false;
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'background') wasBg = true;
      else if (s === 'active' && wasBg) {
        wasBg = false;
        setTips(tipsStore.nextTips());
      }
    });
    return () => sub.remove();
  }, []);
  const tone = TONE[scheme];
  return (
    <Appear style={{ flex: 1 }}>
      <View style={{ flex: 1 }} />
      <View accessible accessibilityRole="text" accessibilityLabel={label} style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: GAP * line.em }}>
        <ShineText line={line} center={center} tone={tone} />
        <WavingHand size={HAND * line.em} />
      </View>
      <View style={{ flexGrow: 1, flexShrink: 0, flexBasis: 0, paddingHorizontal: 8 }}>
        {compact ? null : (
          <>
            <Text style={{ ...type.title, color: c.textPrimary, paddingTop: 24, paddingBottom: 6 }}>{t('chat.ask')}</Text>
            <View style={{ flexDirection: 'row', gap: 10, paddingBottom: 12 }}>
              <Arrows n={tips.length} color={c.borderStrong} />
              <View style={{ flex: 1 }}>
                {tips.map((s) => <Tip key={s} text={s} color={tone.text} onPick={onPick} />)}
              </View>
            </View>
          </>
        )}
      </View>
    </Appear>
  );
}
