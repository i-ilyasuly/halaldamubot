import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { Icon } from '../components/Icon';
import type { Colors } from '../theme/tokens';
import { PlaceMap } from './PlaceMap';
import { toPoints } from './points';

export type PlaceTone = 'halal' | 'warn' | 'expired';
export type PlaceItem = { id: string; title: string; sub: string; tone: PlaceTone; badge: string; lat?: number; lon?: number };

export function toneOf(c: Colors, tone: PlaceTone) {
  return tone === 'halal' ? { bg: c.halalBg, fg: c.halalFg } : tone === 'warn' ? { bg: c.warnBg, fg: c.warnFg } : { bg: c.expiredBg, fg: c.expiredFg };
}

export function StatusBadge({ tone, text }: { tone: PlaceTone; text: string }) {
  const { c } = useTheme();
  const { bg, fg } = toneOf(c, tone);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4, paddingTop: 4, paddingBottom: 4, paddingLeft: 8, paddingRight: 10, borderRadius: 999, backgroundColor: bg, height: 24 }}>
      <Icon name={tone === 'halal' ? 'check12' : 'clock12'} color={fg} size={12} />
      <Text style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 16, color: fg }}>{text}</Text>
    </View>
  );
}

export function PrimaryButton({ label, onPress, flex }: { label: string; onPress?: () => void; flex?: number }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ height: 48, borderRadius: 999, paddingHorizontal: 20, alignItems: 'center', justifyContent: 'center', backgroundColor: c.brandPrimary, ...(flex ? { flexGrow: flex, flexBasis: 0 } : {}) }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: c.textOnBrand }}>{label}</Text>
    </Pressable>
  );
}
export function OutlineButton({ label, onPress, flex }: { label: string; onPress?: () => void; flex?: number }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ height: 48, borderRadius: 999, paddingHorizontal: 20, alignItems: 'center', justifyContent: 'center', backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault, ...(flex ? { flexGrow: flex, flexBasis: 0 } : {}) }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{label}</Text>
    </Pressable>
  );
}

// Figma «Ask card»: bg/surface r18 pad 14 gap 10.
export function AskLocationCard({ title, desc, share, city, onShare, onCity }: { title: string; desc: string; share: string; city: string; onShare?: () => void; onCity?: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.bgSurface }}>
      <View style={{ width: 44, height: 44, borderRadius: 999, backgroundColor: c.brandSoft, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="pin" color={c.brandPrimary} size={22} />
      </View>
      <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: c.textPrimary }}>{title}</Text>
      <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{desc}</Text>
      <PrimaryButton label={share} onPress={onShare} />
      <OutlineButton label={city} onPress={onCity} />
    </View>
  );
}

// ---- Стильделген карта (Figma «Map»): веб пен кілтсіз құрастыруда. Нағыз карта — PlaceMap.native.tsx. ----
export type MapSpec = {
  ellipse: { x: number; y: number; w: number; h: number };
  roads: { x: number; y: number; w: number; h: number; deg: number }[]; // deg — CSS (сағат тілі бойынша)
  pins: { x: number; y: number; n: number; selected?: boolean }[];
  me: { x: number; y: number };
};
export const MAP_MINI: MapSpec = {
  ellipse: { x: 180.5, y: 7.5, w: 180.5, h: 67.5 },
  roads: [
    { x: 0, y: 52.5, w: 361, h: 10, deg: 8 }, { x: 0, y: 105, w: 361, h: 14, deg: -6 },
    { x: 108.3, y: -20, w: 12, h: 190, deg: 0 }, { x: 252.7, y: -20, w: 9, h: 190, deg: -12 },
    { x: 0, y: 15, w: 361, h: 6, deg: -22 },
  ],
  pins: [{ x: 90, y: 40, n: 1, selected: true }, { x: 230, y: 70, n: 2 }, { x: 160, y: 100, n: 3 }],
  me: { x: 162.45, y: 78 },
};
export const MAP_FULL: MapSpec = {
  ellipse: { x: 196.5, y: 42.6, w: 196.5, h: 383.4 },
  roads: [
    { x: 0, y: 298.2, w: 393, h: 10, deg: 8 }, { x: 0, y: 596.4, w: 393, h: 14, deg: -6 },
    { x: 117.9, y: -20, w: 12, h: 892, deg: 0 }, { x: 275.1, y: -20, w: 9, h: 892, deg: -12 },
    { x: 0, y: 85.2, w: 393, h: 6, deg: -22 },
  ],
  pins: [{ x: 110, y: 230, n: 1, selected: true }, { x: 270, y: 330, n: 2 }, { x: 190, y: 420, n: 3 }, { x: 70, y: 470, n: 4 }],
  me: { x: 176.85, y: 443.04 },
};

export function MapCanvas({ spec, width, height, radius = 0 }: { spec: MapSpec; width: number | string; height: number; radius?: number }) {
  const { c } = useTheme();
  return (
    <View style={{ width: width as any, height, borderRadius: radius, overflow: 'hidden', backgroundColor: c.bgSurface2 }}>
      <View style={{ position: 'absolute', left: spec.ellipse.x, top: spec.ellipse.y, width: spec.ellipse.w, height: spec.ellipse.h, borderRadius: 999, backgroundColor: c.brandSoft }} />
      {spec.roads.map((r, i) => (
        <View key={i} style={{ position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, backgroundColor: c.bgBase, transformOrigin: '0px 0px', transform: [{ rotate: `${r.deg}deg` }] }} />
      ))}
      {spec.pins.map((p) => {
        const s = p.selected ? 34 : 28;
        return (
          <View key={p.n} style={{ position: 'absolute', left: p.x, top: p.y, width: s, height: s, borderRadius: 999, borderWidth: 2, borderColor: c.brandPrimary, backgroundColor: p.selected ? c.brandPrimary : c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 15, color: p.selected ? '#ffffff' : c.brandPrimary }}>{p.n}</Text>
          </View>
        );
      })}
      <View style={{ position: 'absolute', left: spec.me.x, top: spec.me.y, width: 18, height: 18, borderRadius: 999, borderWidth: 3, borderColor: c.bgBase, backgroundColor: c.brandPrimary }} />
    </View>
  );
}

export function PlaceRow({ n, item }: { n: number; item: PlaceItem }) {
  const { c } = useTheme();
  return (
    <View style={{ height: 66, flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 14, backgroundColor: c.bgSurface }}>
      <View style={{ width: 28, height: 28, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: '#ffffff' }}>{n}</Text>
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{item.title}</Text>
        <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{item.sub}</Text>
      </View>
      <StatusBadge tone={item.tone} text={item.badge} />
    </View>
  );
}

function RadiusChip({ label, active, onPress }: { label: string; active: boolean; onPress?: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ paddingVertical: 8, paddingHorizontal: active ? 14 : 14, borderRadius: 999, alignItems: 'center', justifyContent: 'center', backgroundColor: active ? c.brandPrimary : c.bgBase, ...(active ? {} : { borderWidth: 1, borderColor: c.borderStrong }), minWidth: 0 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: active ? c.textOnBrand : c.textPrimary }}>{label}</Text>
    </Pressable>
  );
}

export type PlacesData = { title: string; radii: string[]; active: number; items: PlaceItem[]; openLabel: string };

// Figma «2 · Нәтиже»: тақырып, радиус чиптері, шағын карта, 3 орын, «Картада ашу».
export function PlacesResult({ d, onRadius, onOpen }: { d: PlacesData; onRadius?: (i: number) => void; onOpen?: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 12 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: c.textPrimary }}>{d.title}</Text>
      <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }}>
        {d.radii.map((r, i) => <RadiusChip key={r} label={r} active={i === d.active} onPress={() => onRadius?.(i)} />)}
      </View>
      <PlaceMap spec={MAP_MINI} points={toPoints(d.items)} width="100%" height={150} radius={18} lite />
      <View style={{ gap: 8 }}>
        {d.items.map((it, i) => <PlaceRow key={it.id} n={i + 1} item={it} />)}
      </View>
      <PrimaryButton label={d.openLabel} onPress={onOpen} />
    </View>
  );
}
