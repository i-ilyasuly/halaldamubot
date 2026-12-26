import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { nextTips } from '../chat/tips';
import { AppState, PixelRatio, Pressable, Text, useWindowDimensions, View } from 'react-native';
import Animated, { useDerivedValue } from 'react-native-reanimated';
import Svg, { Path } from 'react-native-svg';
import { dimmed, show } from '../theme/motion';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { t } from '../i18n';
import { bandCenter, layoutText, shineLine } from '../thinking/model';
import { ShineText, Tone, useShineClock } from '../thinking/Thinking';
import { WavingHand } from './WavingHand';

// Сұрғылт жазу, ішімен жасыл түс жүреді; әріптен тыс жарық жоқ (Патша, 2026-12-26).
const TONE: Record<'light' | 'dark', Tone> = { light: { text: '#85858c', light: '#12a150' }, dark: { text: '#7d8380', light: '#5fe39a' } };
const HAND = 1.35, GAP = 0.32; // қол белгісі мен арасы, em
const ROW = 44, STEM = 9, TURN = 16, TIP = 36;

// Сұрақтың астынан төмен түсіп, әр ұсынысқа жұмсақ бұрылатын стрелка.
function Arrows({ n, color }: { n: number; color: string }) {
  const y = (i: number) => ROW * i + ROW / 2;
  const line = { stroke: color, strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round', fill: 'none' } as const;
  return (
    <Svg width={TIP + 2} height={ROW * n}>
      <Path {...line} d={`M${STEM} 2V${y(n - 1) - TURN}`} />
      {Array.from({ length: n }, (_, i) => (
        <Path key={i} {...line} d={`M${STEM} ${y(i) - TURN}Q${STEM} ${y(i)} ${STEM + TURN} ${y(i)}H${TIP}M${TIP - 5} ${y(i) - 4.5}L${TIP} ${y(i)}L${TIP - 5} ${y(i) + 4.5}`} />
      ))}
    </Svg>
  );
}

/** Бос чат: ортада сәлемдесу, астында сол жақта сұрақ пен жазу ұсыныстары. Пернетақта ашылса, тек сәлемдесу қалады. */
export function ChatEmpty({ compact, onPick }: { compact: boolean; onPick: (text: string) => void }) {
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
  // Ұсыныстар бет көзден таса болғанда ауысады: басқа бетке өткенде не қосымшадан шыққанда.
  const [tips, setTips] = useState(nextTips);
  useFocusEffect(useCallback(() => () => setTips(nextTips()), []));
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => { if (s === 'background') setTips(nextTips()); });
    return () => sub.remove();
  }, []);
  const tone = TONE[scheme];
  return (
    <Animated.View entering={show} style={{ flex: 1 }}>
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
                {tips.map((s) => (
                  <Pressable key={s} onPress={() => onPick(s)} accessibilityRole="button" style={({ pressed }) => ({ height: ROW, justifyContent: 'center', opacity: dimmed(pressed) })}>
                    <Text numberOfLines={1} style={{ ...type.chat, color: tone.text }}>{s}</Text>
                  </Pressable>
                ))}
              </View>
            </View>
          </>
        )}
      </View>
    </Animated.View>
  );
}
