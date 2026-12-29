import React, { ComponentRef, useRef, useState } from 'react';
import { GestureResponderEvent, Text, View } from 'react-native';
import { SIZES } from '../chat/answerStyle';
import { t } from '../i18n';
import { font } from '../theme/fonts';
import { SHADOW } from '../theme/shadow';
import { TINTS } from '../theme/tiles';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';

const KNOB = 26;
const snap = (v: number) => Math.min(SIZES.max, Math.max(SIZES.min, Math.round(v / SIZES.step) * SIZES.step));

/** Мәтін өлшемінің жүгірткісі. onTry — сүйреп жатқанда (үлгі бірден өзгереді), onDone — саусақ көтерілгенде (сақталады). */
export function SizeSlider({ value, onTry, onDone }: { value: number; onTry: (v: number) => void; onDone: (v: number) => void }) {
  const { c, scheme } = useTheme();
  const [w, setW] = useState(0);
  const now = useRef(value);
  now.current = value;
  const left = useRef(0), track = useRef<ComponentRef<typeof View>>(null);
  const run = Math.max(1, w - KNOB), share = (value - SIZES.min) / (SIZES.max - SIZES.min);
  const put = (e: GestureResponderEvent) => {
    const v = snap(SIZES.min + ((e.nativeEvent.pageX - left.current - KNOB / 2) / run) * (SIZES.max - SIZES.min));
    if (v !== now.current) onTry(v);
  };
  const by = (d: number) => { const v = snap(value + d); onTry(v); onDone(v); };
  return (
    <View style={{ gap: 4 }}>
      <View style={{ flexDirection: 'row', alignItems: 'baseline' }}>
        <Text style={{ flex: 1, ...type.body, color: c.textPrimary }}>{t('look.size')}</Text>
        <Text style={{ ...type.label, color: c.textSecondary }}>{value} %</Text>
      </View>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
        <Text allowFontScaling={false} style={{ fontFamily: font.medium, fontSize: 13, color: c.textSecondary }}>А</Text>
        <View ref={track} accessible accessibilityRole="adjustable" accessibilityLabel={t('look.size')} accessibilityValue={{ min: SIZES.min, max: SIZES.max, now: value }}
          accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]} onAccessibilityAction={(e) => by(e.nativeEvent.actionName === 'increment' ? SIZES.step : -SIZES.step)}
          onLayout={(e) => { setW(e.nativeEvent.layout.width); track.current?.measureInWindow((x) => { left.current = x; }); }}
          onStartShouldSetResponder={() => true} onMoveShouldSetResponder={() => true} onResponderTerminationRequest={() => false}
          onResponderGrant={put} onResponderMove={put} onResponderRelease={() => onDone(now.current)} onResponderTerminate={() => onDone(now.current)}
          style={{ flex: 1, height: 44, justifyContent: 'center' }}>
          <View style={{ height: 6, borderRadius: 3, backgroundColor: c.bgSurface2, overflow: 'hidden' }}>
            <View style={{ width: share * run + KNOB / 2, height: 6, backgroundColor: TINTS[scheme].green }} />
          </View>
          <View style={{ position: 'absolute', left: share * run, width: KNOB, height: KNOB, borderRadius: KNOB / 2, backgroundColor: '#ffffff', boxShadow: SHADOW.lift, borderWidth: 1, borderColor: c.borderDefault }} />
        </View>
        <Text allowFontScaling={false} style={{ fontFamily: font.medium, fontSize: 21, color: c.textSecondary }}>А</Text>
      </View>
    </View>
  );
}
