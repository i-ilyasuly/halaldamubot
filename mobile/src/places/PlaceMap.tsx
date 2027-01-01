import React, { useEffect, useState } from 'react';
import { Image, Pressable, Text, useWindowDimensions, View } from 'react-native';
import { font } from '../theme/fonts';
import { STATUS } from '../theme/status';
import { useTheme } from '../theme/useTheme';
import { aimAt, zoomFor } from './camera';
import { CLUSTER_ZOOM, clusterFocus, clusterPoints } from './clusters';
import { pinOf } from './pins';
import { NAMED, Tag } from './Tag';
import { project, TAG, TAG_ON, View as View3 } from './tags';
import { useTags } from './useTags';
import type { StatusKind } from '../theme/glyphs';
import { MapCanvas, MapSpec } from './PlacesParts';

export type MapPoint = { id: string; title: string; lat: number; lon: number; kind: StatusKind };
export type MapCameraView = { lat: number; lon: number; zoom: number; heading: number };
export type PlaceMapHandle = {
  zoomTap: (by: number) => void;
  zoomHoldStart: (dir: 1 | -1) => void;
  zoomHoldStop: () => void;
};
export type PlaceMapProps = {
  spec: MapSpec; // кілт/координат жоқта көрсетілетін стильдендірілген карта
  points: MapPoint[]; // маңыздысынан бастап: атауы алдымен соларға жазылады
  me?: { lat: number; lon: number }; // орын табылмаса да картаны пайдаланушы тұрған жерден ашу
  only?: ReadonlySet<string>; // берілсе, тек осылар көрінеді (санат, іздеу)
  selected?: string;
  onSelect?: (id: string) => void;
  onTouch?: () => void; // пайдаланушы картаны қолымен жылжытты
  onViewChange?: (view: MapCameraView) => void; // камера тоқтағанда орталығы, zoom мен heading хабарланады
  onClusterFocus?: (at: { lat: number; lon: number; delta: number }) => void; // санды кластер басылғанда соған жақындату
  mapRef?: React.RefObject<PlaceMapHandle | null>; // «+» / «−» батырмаларын қайта рендерсіз, 60 FPS басқару
  width: number | string;
  height: number;
  radius?: number;
  lite?: boolean; // чаттағы шағын карта: қозғалмайды
  focus?: { lat: number; lon: number; delta: number; n?: number; jump?: boolean; near?: boolean }; // n өзгерсе, сол жерге қайта апарады; jump — ұшып емес, лезде; near — үлкейтіп тұрған карта кішірейтілмейді
  reveal?: { lat: number; lon: number; n: number }; // карточка сырғытылды: мекеме көрінбей тұрса ғана карта соған қарай жылжиды
  zoom?: { by: number; n: number }; // n өзгерген сайын карта by деңгейге жақындайды не алыстайды
  north?: number; // өзгерген сайын карта солтүстікке (heading = 0) түзеледі
  topPadding?: number;
  // берілсе, карта барлық нүктені емес, осы жерді көрсетеді
  bottomPadding?: number; // төменгі парақ жауып тұрған биіктік (Google белгісі көрінуі керек)
};

// Веб (тек экранды тексеруге): көшелері шартты карта, белгілері нағыз. Нағыз карта — PlaceMap.native.tsx.
export function PlaceMap({ spec, points, only, me, selected, onSelect, onClusterFocus, mapRef, width, height, radius, focus, zoom, lite, topPadding = 0, bottomPadding = 0 }: PlaceMapProps) {
  const { scheme } = useTheme();
  const { width: screen } = useWindowDimensions();
  if (!lite && typeof window !== 'undefined') (window as unknown as { mapFocus?: unknown }).mapFocus = focus; // камера қайда қарап тұрғанын тексеруге
  const w = lite ? screen - 32 : screen, aim = focus ? { lat: focus.lat, lon: focus.lon, dLat: focus.delta, dLon: focus.delta } : aimAt(lite && me ? [...points, me] : points);
  const [extra, setExtra] = useState(0);
  useEffect(() => { if (zoom) setExtra((v) => v + zoom.by); }, [zoom]);
  useEffect(() => {
    if (!mapRef) return;
    let holdTimer: ReturnType<typeof setInterval> | null = null;
    const stop = () => { if (holdTimer) { clearInterval(holdTimer); holdTimer = null; } };
    mapRef.current = {
      zoomTap: (by) => setExtra((v) => v + by),
      zoomHoldStart: (dir) => { stop(); holdTimer = setInterval(() => setExtra((v) => v + dir * 0.2), 60); },
      zoomHoldStop: stop,
    };
    return () => { stop(); if (mapRef.current) mapRef.current = null; };
  }, [mapRef]);
  const z = zoomFor(aim, w, height - topPadding - bottomPadding) + extra;
  const view: View3 = { lat: aim.lat, lon: aim.lon, zoom: z };
  const visible = points.filter((p) => !only || only.has(p.id));
  const clustered = !lite && z > 0 && z < CLUSTER_ZOOM && visible.length > 25;
  const clusters = clustered ? clusterPoints(visible, z) : [];
  const { tags, chosen } = useTags({ points: clustered ? [] : points, only, me, selected: lite ? undefined : selected, view, w, h: height, lite });
  const at = project(view), midY = topPadding + (height - topPadding - bottomPadding) / 2;
  const put = (p: { lat: number; lon: number }, left: number, top: number) => ({ position: 'absolute' as const, left: w / 2 + at(p).x - left, top: midY + at(p).y - top });
  const green = STATUS[scheme].active;
  return (
    <View>
      <MapCanvas spec={points.length ? { ...spec, pins: [], me: { x: -99, y: -99 } } : spec} width={width} height={height} radius={radius} />
      <View pointerEvents="box-none" style={{ position: 'absolute', inset: 0, overflow: 'hidden', borderRadius: radius }}>
        {clustered ? clusters.map((cl) => {
          if (cl.single) {
            const p = cl.single, pin = NAMED.has(p.kind) ? 30 : 22;
            return <Pressable key={p.id} onPress={() => onSelect?.(p.id)} style={{ ...put(p, pin / 2, pin / 2), zIndex: pinOf(scheme, p.kind).z }}><Image source={pinOf(scheme, p.kind).image} style={{ width: pin, height: pin }} /></Pressable>;
          }
          const sz = cl.count >= 100 ? 44 : cl.count >= 10 ? 38 : 34;
          return (
            <Pressable key={cl.id} onPress={() => onClusterFocus?.(clusterFocus(cl))} style={{ ...put(cl, sz / 2, sz / 2), width: sz, height: sz, borderRadius: sz / 2, backgroundColor: cl.activeCount > 0 ? green.icon : STATUS[scheme].none.icon, alignItems: 'center', justifyContent: 'center', zIndex: 8 }}>
              <Text style={{ fontFamily: font.bold, fontSize: cl.count >= 100 ? 12 : 13, color: '#ffffff' }}>{cl.count}</Text>
            </Pressable>
          );
        }) : (
          <>
            {visible.map((p) => { const pin = NAMED.has(p.kind) ? 30 : 22; return <Image key={p.id} source={pinOf(scheme, p.kind).image} style={{ ...put(p, pin / 2, pin / 2), width: pin, height: pin, zIndex: pinOf(scheme, p.kind).z }} />; })}
            {tags.map(({ p, w: tw, side }) => <Pressable key={`${p.id}-${side}`} testID="tag" onPress={() => onSelect?.(p.id)} style={{ zIndex: 7, ...put(p, side === 'left' ? tw - TAG.at : TAG.at, TAG.h / 2) }}><Tag title={p.title} kind={p.kind} scheme={scheme} side={side} /></Pressable>)}
            {chosen && NAMED.has(chosen.kind) ? <View testID="chosen" style={{ zIndex: 10, ...put(chosen, TAG_ON.at, TAG_ON.h / 2), transform: [{ translateY: -5 }] }}><Tag title={chosen.title} kind={chosen.kind} scheme={scheme} on /></View> : null}
          </>
        )}
        {me ? <View style={{ zIndex: 9, ...put(me, 7, 7), width: 14, height: 14, borderRadius: 7, borderWidth: 2, borderColor: '#fff', backgroundColor: '#4285f4' }} /> : null}
      </View>
    </View>
  );
}
