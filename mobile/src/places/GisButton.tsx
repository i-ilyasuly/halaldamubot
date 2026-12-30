import React, { useState } from 'react';
import { Pressable, Text } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { t } from '../i18n';
import { dimmed } from '../theme/motion';
import { font } from '../theme/fonts';

// 2GIS логотипінің өз түстері (2gis.kz белгішесінен өлшенді, 2026-12-28).
const GIS = { green: '#19aa1e', yellow: '#ffb919', blue: '#0073fa', lime: '#82d714' } as const;

/** «2GIS» түймесі логотипінің түстерімен: қысқа басу — 2GIS, ұзақ басу — Яндекс/Google таңдауы. */
export function GisButton({ height, onPress, onLongPress }: { height: number; onPress: () => void; onLongPress?: () => void }) {
  const [w, setW] = useState(0);
  const h = height, top = [h * 0.16, h * 0.27], low = [h * 0.86, h * 0.75]; // жолақтар логотиптегідей оңға қарай жақындайды
  const x = w / 2 - 25, y = h / 2 - 1.5; // көк белгі мен жазу бірге ортада тұрады
  return (
    <Pressable onPress={onPress} onLongPress={onLongPress} delayLongPress={360} onLayout={(e) => setW(e.nativeEvent.layout.width)} accessibilityRole="button" accessibilityLabel={t('place.route')}
      style={({ pressed }) => ({ flexGrow: 1, flexBasis: 0, height, borderRadius: 999, overflow: 'hidden', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingLeft: 17, backgroundColor: GIS.green, opacity: dimmed(pressed) })}>
      {w ? (
        <Svg width={w} height={h} style={{ position: 'absolute', left: 0, top: 0 }}>
          <Path d={`M0 0H${w}V${top[1]}L0 ${top[0]}Z`} fill={GIS.yellow} />
          <Path d={`M0 ${h}H${w}V${low[1]}L0 ${low[0]}Z`} fill={GIS.lime} />
          <Path d={`M0 ${top[0]}L${w} ${top[1]}M0 ${low[0]}L${w} ${low[1]}`} stroke="#ffffff" strokeWidth={1.3} />
          <Path d={`M${x} ${y + 9.5}C${x} ${y + 6.5} ${x - 5.5} ${y + 5} ${x - 5.5} ${y}A5.5 5.5 0 1 1 ${x + 5.5} ${y}C${x + 5.5} ${y + 5} ${x} ${y + 6.5} ${x} ${y + 9.5}Z`} fill={GIS.blue} stroke="#ffffff" strokeWidth={1.3} strokeLinejoin="round" />
        </Svg>
      ) : null}
      <Text style={{ fontFamily: font.bold, fontSize: 14, lineHeight: 18, color: '#ffffff' }}>{t('place.route')}</Text>
    </Pressable>
  );
}
