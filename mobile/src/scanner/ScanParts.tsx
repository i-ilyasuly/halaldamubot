import React from 'react';
import { ScrollView, Text, View } from 'react-native';
import Svg, { Path, Rect } from 'react-native-svg';
import { useTheme } from '../theme/useTheme';
import { Icon } from '../components/Icon';
import { labelBg, labelText, scanColors, scanTone, ScanTone } from './scanTheme';
import { type } from '../theme/type';

export type Rect4 = { x: number; y: number; w: number; h: number };
// Ұяшық: Figma-да кадр = тік төртбұрыш + 4px (әр жағынан), ішінде r14, толтыру .16, бұрыш қапсырмалары 4px.
export type ScanCardData = {
  title: string; subtitle: string; tone: ScanTone; markerText: string;
  kind?: 'product' | 'place'; num?: number;
};
export type ScanItem = { id: string; frame: Rect4; tone: ScanTone; label: string; card?: ScanCardData };

export function ScanCell({ frame, tone }: { frame: Rect4; tone: ScanTone }) {
  const col = scanTone[tone];
  const W = frame.w - 8, H = frame.h - 8;
  // Figma бұрыш қапсырмасы: екі иілімді қисық (r14, қолы 26), төрт бұрышқа айналдырылған.
  const tl = (x: number, y: number, sx: number, sy: number) => {
    const X = (v: number) => (x + sx * v).toFixed(4), Y = (v: number) => (y + sy * v).toFixed(4);
    return `M${X(0)} ${Y(26)}V${Y(14)}C${X(0)} ${Y(10.287)} ${X(1.475)} ${Y(6.726)} ${X(4.1005)} ${Y(4.1005)}C${X(6.726)} ${Y(1.475)} ${X(10.287)} ${Y(0)} ${X(14)} ${Y(0)}H${X(26)}`;
  };
  const brackets = tl(0, 0, 1, 1) + tl(W, 0, -1, 1) + tl(W, H, -1, -1) + tl(0, H, 1, -1);
  return (
    <Svg style={{ position: 'absolute', left: frame.x, top: frame.y }} width={frame.w} height={frame.h} viewBox={`0 0 ${frame.w} ${frame.h}`} fill="none">
      <Rect x={4} y={4} width={W} height={H} rx={14} fill={col} fillOpacity={0.16} />
      <Path transform="translate(4 4)" d={brackets} stroke={col} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export function ScanLabel({ frame, tone, text, flip }: { frame: Rect4; tone: ScanTone; text: string; flip?: boolean }) {
  // Белгі әдепкіде ұяшық үстінен 17px жоғары тұрады; тауар экран төбесіне тақалса (flip), ішіне түседі — статус-бар мен Бета астына кірмейді.
  return (
    <View pointerEvents="none" style={{ position: 'absolute', left: frame.x + frame.w / 2 - 200, width: 400, top: flip ? frame.y + 8 : frame.y - 17, alignItems: 'center' }}>
      <View style={{ paddingVertical: 4, paddingHorizontal: 9, borderRadius: 9, backgroundColor: labelBg[tone], boxShadow: '0px 4px 14px rgba(0,0,0,0.18)' }}>
        <Text numberOfLines={1} style={{ ...type.labelStrong, color: labelText[tone] }}>{text}</Text>
      </View>
    </View>
  );
}

/** Бос камерадағы нәзік бұрыш бағыттауышы: тауар танылған сәтте өшеді. */
export function Viewfinder({ size = 236 }: { size?: number }) {
  const { c: theme } = useTheme();
  const c = 28, r = 16, W = size - 4, H = size - 4;
  const corner = (x: number, y: number, sx: number, sy: number) => {
    const X = (v: number) => (x + sx * v).toFixed(2), Y = (v: number) => (y + sy * v).toFixed(2);
    return `M${X(0)} ${Y(c)}V${Y(r)}Q${X(0)} ${Y(0)} ${X(r)} ${Y(0)}H${X(c)}`;
  };
  const d = corner(0, 0, 1, 1) + corner(W, 0, -1, 1) + corner(W, H, -1, -1) + corner(0, H, 1, -1);
  return (
    <View pointerEvents="none" style={{ position: 'absolute', inset: 0, alignItems: 'center', justifyContent: 'center' }}>
      <Svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} fill="none">
        <Path transform="translate(2 2)" d={d} stroke={theme.scannerFrame} strokeOpacity={0.85} strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
      </Svg>
    </View>
  );
}

function Marker({ tone, text }: { tone: ScanTone; text: string }) {
  const { scheme } = useTheme();
  const sc = scanColors[scheme];
  return (
    <View style={{ alignSelf: 'flex-start', paddingVertical: 4, paddingHorizontal: 10, borderRadius: 8, backgroundColor: sc.marker[tone] }}>
      <Text style={{ ...type.labelStrong, color: sc.markerText }}>{text}</Text>
    </View>
  );
}

function ImageIcon({ color }: { color: string }) {
  return <Icon name="imageLg" color={color} size={26} />;
}

export function WideCard({ d }: { d: ScanCardData }) {
  const { c, scheme } = useTheme();
  const sc = scanColors[scheme];
  const place = d.kind === 'place';
  return (
    <View style={{ width: 353, height: 96, flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 20, backgroundColor: sc.cardBg, boxShadow: `0px 4px 14px ${sc.cardShadow}` }}>
      <View style={{ width: 72, height: 72, borderRadius: place ? 36 : 14, backgroundColor: place ? sc.logoBg : sc.cardImg, alignItems: 'center', justifyContent: 'center' }}>
        {place ? <Icon name="store" color={c.brandPrimary} size={32} /> : <ImageIcon color={sc.cardImgIcon} />}
      </View>
      <View style={{ flex: 1, height: 64, gap: 3 }}>
        <Text numberOfLines={1} style={{ ...type.heading, color: sc.title }}>{d.title}</Text>
        <Text numberOfLines={1} style={{ ...type.label, color: sc.sub }}>{d.subtitle}</Text>
        <Marker tone={d.tone} text={d.markerText} />
      </View>
    </View>
  );
}

export function TileCard({ d, width, height, oneLine }: { d: ScanCardData; width: number; height: number; oneLine?: boolean }) {
  const { scheme } = useTheme();
  const sc = scanColors[scheme];
  return (
    <View style={{ width, height, padding: 8, gap: 8, borderRadius: 20, backgroundColor: sc.cardBg, boxShadow: `0px 4px 14px ${sc.cardShadow}` }}>
      <View style={{ height: 78, borderRadius: 14, backgroundColor: sc.cardImg, alignItems: 'center', justifyContent: 'center' }}>
        <ImageIcon color={sc.cardImgIcon} />
        <View style={{ position: 'absolute', left: 6, top: 6, width: 22, height: 22, borderRadius: 11, backgroundColor: scanTone[d.tone], alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ ...type.labelStrong, color: sc.badgeText[d.tone] }}>{d.num}</Text>
        </View>
      </View>
      <View style={{ paddingHorizontal: 4, gap: 2 }}>
        <Text numberOfLines={oneLine ? 1 : undefined} ellipsizeMode="clip" style={{ ...type.bodyStrong, color: sc.title }}>{d.title}</Text>
        <Text numberOfLines={1} style={{ ...type.label, color: sc.sub }}>{d.subtitle}</Text>
      </View>
      <View style={{ paddingHorizontal: 4 }}><Marker tone={d.tone} text={d.markerText} /></View>
    </View>
  );
}

// Төменгі карточкалар: 1 — кең, 2 — екі баған, 3+ — көлденең сырғу. Төменгі шеті экраннан 100px жоғары.
export function ScanCards({ cards }: { cards: ScanCardData[] }) {
  if (cards.length === 0) return null;
  if (cards.length === 1) {
    return <View pointerEvents="box-none" style={{ position: 'absolute', left: 0, right: 0, bottom: 100, alignItems: 'center' }}><WideCard d={cards[0]} /></View>;
  }
  const w = cards.length === 2 ? 170 : 150;
  const gap = cards.length === 2 ? 12 : 10;
  return (
    <View style={{ position: 'absolute', left: 0, right: 0, bottom: 100 }}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 20, gap, alignItems: 'flex-start' }}>
        {cards.map((c, i) => <TileCard key={i} d={c} width={w} oneLine={cards.length === 2} height={cards.length > 2 && c.title.length > 17 ? 184 : 167} />)}
      </ScrollView>
    </View>
  );
}
