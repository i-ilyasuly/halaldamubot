import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { Icon } from '../components/Icon';
import { branchParts, rowAddress } from './address';
import { ListCard } from './ListCard';
import { PlaceMap } from './PlaceMap';
import { toPoints } from './points';
import type { PlaceDetail } from './store';
import { type } from '../theme/type';
import { kindOf, Tone } from '../components/AnswerCard';
import { Status, StatusKind } from '../components/Status';
import { useHue } from '../theme/hue';
import { TILE_ALPHA } from '../theme/tiles';
import { t } from '../i18n';

export type PlaceTone = 'halal' | 'warn' | 'expired' | 'haram'; // haram — сертификаты тоқтатылған
export type PlaceItem = { id: string; title: string; sub: string; tone: PlaceTone; lat?: number; lon?: number };
/** Карта бетіндегі тізімнің қатары (чатта — ListCard). */
export type RowItem = { title: string; sub: string; tone: Tone; kind?: StatusKind };

/** blue — чаттағы «картадан көру»: сайттағы «Белсенді» белгісінің көгі (Патша, 2026-12-28). */
export function PrimaryButton({ label, onPress, flex, small, blue }: { label: string; onPress?: () => void; flex?: number; small?: boolean; blue?: boolean }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ height: small ? 36 : 40, borderRadius: 999, paddingHorizontal: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: blue ? c.blue : c.tonalBg, ...(flex ? { flexGrow: flex, flexBasis: 0 } : {}) }}>
      <Text style={{ ...type.bodyStrong, color: blue ? c.textOnBlue : c.tonalFg }}>{label}</Text>
    </Pressable>
  );
}
export function OutlineButton({ label, onPress, flex, small, height = small ? 36 : 40 }: { label: string; onPress?: () => void; flex?: number; small?: boolean; height?: number }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ height, borderRadius: 999, paddingHorizontal: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault, ...(flex ? { flexGrow: flex, flexBasis: 0 } : {}) }}>
      <Text style={{ ...type.bodyStrong, color: c.textPrimary }}>{label}</Text>
    </Pressable>
  );
}

// Figma «Ask card»: bg/surface r18 pad 14 gap 10.
export function AskLocationCard({ title, desc, share, city, onShare, onCity }: { title: string; desc: string; share: string; city: string; onShare?: () => void; onCity?: () => void }) {
  const { c, scheme } = useTheme();
  const red = useHue()('pin', c.brandPrimary);
  return (
    <View style={{ padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.bgSurface }}>
      <View style={{ width: 44, height: 44, borderRadius: 999, backgroundColor: red + TILE_ALPHA[scheme], alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="pin" color={red} size={24} />
      </View>
      <Text style={{ ...type.heading, color: c.textPrimary }}>{title}</Text>
      <Text style={{ ...type.label, color: c.textSecondary }}>{desc}</Text>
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
            <Text style={{ ...type.labelStrong, color: p.selected ? c.textOnBrand : c.brandPrimary }}>{p.n}</Text>
          </View>
        );
      })}
      <View style={{ position: 'absolute', left: spec.me.x, top: spec.me.y, width: 18, height: 18, borderRadius: 999, borderWidth: 3, borderColor: c.bgBase, backgroundColor: c.brandPrimary }} />
    </View>
  );
}

export function PlaceRow({ n, item, onPress }: { n: number; item: RowItem; onPress?: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} accessibilityRole="button"
      style={({ pressed }) => ({ minHeight: 66, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 12, paddingVertical: 12, borderRadius: 14, backgroundColor: pressed ? c.bgSurface2 : c.bgSurface })}>
      <View style={{ width: 28, height: 28, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ ...type.labelStrong, color: c.textOnBrand }}>{n}</Text>
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>{item.title}</Text>
        {item.sub ? <Text numberOfLines={1} style={{ ...type.label, color: c.textSecondary }}>{item.sub}</Text> : null}
      </View>
      <View><Status kind={item.kind ?? kindOf(item.tone)} /></View>
    </Pressable>
  );
}

function RadiusChip({ label, active, onPress }: { label: string; active: boolean; onPress?: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ height: 34, paddingHorizontal: 14, borderRadius: 999, alignItems: 'center', justifyContent: 'center', backgroundColor: active ? c.tonalBg : c.bgBase, borderWidth: 1, borderColor: active ? c.tonalBg : c.borderStrong }}>
      <Text style={{ ...type.labelStrong, color: active ? c.tonalFg : c.textPrimary }}>{label}</Text>
    </Pressable>
  );
}

export type PlacesData = { title: string; say?: string; radii: string[]; active: number; items: PlaceItem[]; openLabel: string; total?: number; kind?: 'eat' | 'shop' | 'visit'; about?: string; brand?: string; note?: string; km?: number; me?: { lat: number; lon: number } };

// Figma «2 · Нәтиже»: тақырып, радиус чиптері, шағын карта, 3 орын, «Картада ашу».
/** details — сол орындардың толық дерегі (суреті, мерзімі); ескі чаттарда да бар, сондықтан олар да осылай көрінеді. */
export function PlacesResult({ d, details, onRadius, onOpen }: { d: PlacesData; details?: PlaceDetail[]; onRadius?: (i: number) => void; onOpen?: (i?: number) => void }) {
  const { c } = useTheme();
  const items = d.items.map((it) => {
    const p = details?.find((x) => x.id === it.id);
    const at = p?.address ?? '';
    return p ? { ...it, title: p.title, sub: [p.dist, rowAddress(at), d.brand ? branchParts(at).name : ''].filter(Boolean).join(' · '), image: p.image, until: p.until } : { ...it, image: undefined, until: undefined };
  });
  return (
    <View style={{ gap: 12 }}>
      {d.say ? <Text selectable selectionColor={c.select} style={{ ...type.chat, color: c.textPrimary }}>{d.say}</Text> : <Text style={{ ...type.heading, color: c.textPrimary }}>{d.title}</Text>}
      {d.radii.length ? (
        <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }}>
          {d.radii.map((r, i) => <RadiusChip key={r} label={r} active={i === d.active} onPress={() => onRadius?.(i)} />)}
        </View>
      ) : null}
      <View>
        <PlaceMap spec={{ ...MAP_MINI, pins: MAP_MINI.pins.slice(0, d.items.length) }} points={toPoints(items)} me={d.me} width="100%" height={136} radius={18} lite />
        {/* Картаның үстін кез келген жерінен басса, толық карта ашылады (Google-дың өз қосымшасына кетпейді). */}
        <Pressable onPress={() => onOpen?.()} accessibilityRole="button" accessibilityLabel={d.openLabel}
          style={({ pressed }) => ({ position: 'absolute', inset: 0, borderRadius: 18, backgroundColor: pressed ? 'rgba(127,127,127,0.18)' : 'transparent' })} />
      </View>
      <View style={{ gap: 8 }}>
        {d.total && d.total > d.items.length ? <Text style={{ ...type.labelStrong, color: c.textSecondary }}>{t('place.nearest')}</Text> : null}
        {items.map((it, i) => <ListCard key={it.id} n={i + 1} item={{ title: it.title, sub: it.sub, kind: kindOf(it.tone), place: { image: it.image, until: it.until } }} onPress={() => onOpen?.(i)} />)}
      </View>
      {d.note ? <Text style={{ ...type.label, color: c.textSecondary }}>{d.note}</Text> : null}
      <PrimaryButton blue label={d.openLabel} onPress={() => onOpen?.()} />
    </View>
  );
}
