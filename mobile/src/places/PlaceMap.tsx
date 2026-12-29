import React, { useEffect, useState } from 'react';
import { Image, Pressable, useWindowDimensions, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { aimAt, zoomFor } from './camera';
import { pinOf } from './pins';
import { NAMED, Tag } from './Tag';
import { project, TAG, TAG_ON, View as View3 } from './tags';
import { useTags } from './useTags';
import type { StatusKind } from '../theme/glyphs';
import { MapCanvas, MapSpec } from './PlacesParts';

export type MapPoint = { id: string; title: string; lat: number; lon: number; kind: StatusKind };
export type PlaceMapProps = {
  spec: MapSpec; // кілт/координат жоқта көрсетілетін стильдендірілген карта
  points: MapPoint[]; // маңыздысынан бастап: атауы алдымен соларға жазылады
  me?: { lat: number; lon: number }; // орын табылмаса да картаны пайдаланушы тұрған жерден ашу
  only?: ReadonlySet<string>; // берілсе, тек осылар көрінеді (санат, іздеу)
  selected?: string;
  onSelect?: (id: string) => void;
  onTouch?: () => void; // пайдаланушы картаны қолымен жылжытты
  width: number | string;
  height: number;
  radius?: number;
  lite?: boolean; // чаттағы шағын карта: қозғалмайды
  focus?: { lat: number; lon: number; delta: number; n?: number; jump?: boolean; near?: boolean }; // n өзгерсе, сол жерге қайта апарады; jump — ұшып емес, лезде; near — үлкейтіп тұрған карта кішірейтілмейді
  reveal?: { lat: number; lon: number; n: number }; // карточка сырғытылды: мекеме көрінбей тұрса ғана карта соған қарай жылжиды
  zoom?: { by: number; n: number }; // n өзгерген сайын карта by деңгейге жақындайды не алыстайды
  topPadding?: number;
  // берілсе, карта барлық нүктені емес, осы жерді көрсетеді
  bottomPadding?: number; // төменгі парақ жауып тұрған биіктік (Google белгісі көрінуі керек)
};

// Веб (тек экранды тексеруге): көшелері шартты карта, белгілері нағыз. Нағыз карта — PlaceMap.native.tsx.
export function PlaceMap({ spec, points, only, me, selected, onSelect, width, height, radius, focus, zoom, lite, topPadding = 0, bottomPadding = 0 }: PlaceMapProps) {
  const { scheme } = useTheme();
  const { width: screen } = useWindowDimensions();
  if (!lite && typeof window !== 'undefined') (window as unknown as { mapFocus?: unknown }).mapFocus = focus; // камера қайда қарап тұрғанын тексеруге
  const w = lite ? screen - 32 : screen, aim = focus ? { lat: focus.lat, lon: focus.lon, dLat: focus.delta, dLon: focus.delta } : aimAt(lite && me ? [...points, me] : points);
  const [extra, setExtra] = useState(0);
  useEffect(() => { if (zoom) setExtra((v) => v + zoom.by); }, [zoom]);
  const view: View3 = { lat: aim.lat, lon: aim.lon, zoom: zoomFor(aim, w, height - topPadding - bottomPadding) + extra };
  const { tags, chosen } = useTags({ points, only, me, selected: lite ? undefined : selected, view, w, h: height, lite });
  const at = project(view), midY = topPadding + (height - topPadding - bottomPadding) / 2;
  const put = (p: { lat: number; lon: number }, left: number, top: number) => ({ position: 'absolute' as const, left: w / 2 + at(p).x - left, top: midY + at(p).y - top });
  return (
    <View>
      <MapCanvas spec={points.length ? { ...spec, pins: [], me: { x: -99, y: -99 } } : spec} width={width} height={height} radius={radius} />
      <View pointerEvents="box-none" style={{ position: 'absolute', inset: 0, overflow: 'hidden', borderRadius: radius }}>
        {points.filter((p) => !only || only.has(p.id)).map((p) => <Image key={p.id} source={pinOf(scheme, p.kind).image} style={{ ...put(p, 14, 14), width: 28, height: 28, zIndex: pinOf(scheme, p.kind).z }} />)}
        {tags.map(({ p }) => <Pressable key={p.id} testID="tag" onPress={() => onSelect?.(p.id)} style={{ zIndex: 7, ...put(p, TAG.at, TAG.h / 2) }}><Tag title={p.title} kind={p.kind} scheme={scheme} /></Pressable>)}
        {chosen && NAMED.has(chosen.kind) ? <View testID="chosen" style={{ zIndex: 10, ...put(chosen, TAG_ON.at, TAG_ON.h / 2) }}><Tag title={chosen.title} kind={chosen.kind} scheme={scheme} on /></View> : null}
        {me ? <View style={{ zIndex: 9, ...put(me, 7, 7), width: 14, height: 14, borderRadius: 7, borderWidth: 2, borderColor: '#fff', backgroundColor: '#4285f4' }} /> : null}
      </View>
    </View>
  );
}
