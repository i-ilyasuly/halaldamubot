import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Image, PanResponder, Pressable, Text, useWindowDimensions, View } from 'react-native';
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

// Веб: саусақпен/тінтуірмен жылжыту (pan) және үлкейту (zoom) қолдайтын интерактивті карта. Нағыз Google Maps — PlaceMap.native.tsx.
export function PlaceMap({ spec, points, only, me, selected, onSelect, onTouch, onViewChange, onClusterFocus, mapRef, width, height, radius, focus, reveal, zoom, lite, topPadding = 0, bottomPadding = 0 }: PlaceMapProps) {
  const { scheme } = useTheme();
  const { width: screen } = useWindowDimensions();
  if (!lite && typeof window !== 'undefined') (window as unknown as { mapFocus?: unknown }).mapFocus = focus; // камера қайда қарап тұрғанын тексеруге
  const w = typeof width === 'number' ? width : lite ? screen - 32 : Math.min(screen, 430);
  const aim = focus ? { lat: focus.lat, lon: focus.lon, dLat: focus.delta, dLon: focus.delta } : aimAt(lite && me ? [...points, me] : points);
  const [extra, setExtra] = useState(0);
  const [pan, setPan] = useState({ dLat: 0, dLon: 0 });
  const focusKey = focus ? `${focus.lat},${focus.lon},${focus.delta},${focus.n ?? 0}` : '';
  const revealKey = reveal ? `${reveal.lat},${reveal.lon},${reveal.n}` : '';
  useEffect(() => {
    setPan({ dLat: 0, dLon: 0 });
    setExtra(0);
  }, [focusKey, revealKey]);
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

  const baseZ = zoomFor(aim, w, height - topPadding - bottomPadding);
  const z = Math.min(19, Math.max(2, baseZ + extra));
  const curLat = Math.min(80, Math.max(-80, aim.lat + pan.dLat));
  const curLon = aim.lon + pan.dLon;
  const view: View3 = { lat: curLat, lon: curLon, zoom: z };

  const panRef = useRef(pan);
  panRef.current = pan;
  const zRef = useRef(z);
  zRef.current = z;
  const latRef = useRef(curLat);
  latRef.current = curLat;
  const onTouchRef = useRef(onTouch);
  onTouchRef.current = onTouch;
  const onViewRef = useRef(onViewChange);
  onViewRef.current = onViewChange;
  const aimRef = useRef(aim);
  aimRef.current = aim;

  const dragOrigin = useRef({ dLat: 0, dLon: 0 });
  const responder = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponder: () => false,
        onMoveShouldSetPanResponder: (_, g) => !lite && (Math.abs(g.dx) > 4 || Math.abs(g.dy) > 4),
        onPanResponderGrant: () => {
          dragOrigin.current = { ...panRef.current };
          onTouchRef.current?.();
        },
        onPanResponderMove: (_, g) => {
          const scale = 256 * 2 ** zRef.current;
          const cosLat = Math.max(0.15, Math.cos((latRef.current * Math.PI) / 180));
          const dLon = -(g.dx / scale) * 360;
          const dLat = (g.dy / scale) * 360 * cosLat;
          setPan({ dLat: dragOrigin.current.dLat + dLat, dLon: dragOrigin.current.dLon + dLon });
        },
        onPanResponderRelease: () => {
          onViewRef.current?.({
            lat: Math.min(80, Math.max(-80, aimRef.current.lat + panRef.current.dLat)),
            lon: aimRef.current.lon + panRef.current.dLon,
            zoom: zRef.current,
            heading: 0,
          });
        },
      }),
    [lite],
  );

  const visible = points.filter((p) => !only || only.has(p.id));
  const clustered = !lite && z > 0 && z < CLUSTER_ZOOM && visible.length > 25;
  const clusters = clustered ? clusterPoints(visible, z) : [];
  const { tags, chosen } = useTags({ points: clustered ? [] : points, only, me, selected: lite ? undefined : selected, view, w, h: height, lite });
  const at = project(view), midY = topPadding + (height - topPadding - bottomPadding) / 2;
  const put = (p: { lat: number; lon: number }, left: number, top: number) => ({ position: 'absolute' as const, left: w / 2 + at(p).x - left, top: midY + at(p).y - top });
  const green = STATUS[scheme].active;
  const webWheel = lite ? undefined : {
    onWheel: (e: { deltaY?: number; preventDefault?: () => void }) => {
      if (typeof e.deltaY !== 'number' || e.deltaY === 0) return;
      e.preventDefault?.();
      onTouchRef.current?.();
      setExtra((v) => v + (e.deltaY! < 0 ? 0.45 : -0.45));
    },
  };
  return (
    <View
      {...(lite ? {} : responder.panHandlers)}
      {...(webWheel as Record<string, unknown>)}
      style={lite ? undefined : ({ touchAction: 'none', userSelect: 'none', cursor: 'grab' } as never)}
    >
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
            {visible.map((p) => { const pin = NAMED.has(p.kind) ? 30 : 22; return <Pressable key={p.id} onPress={() => onSelect?.(p.id)} style={{ ...put(p, pin / 2, pin / 2), zIndex: pinOf(scheme, p.kind).z }}><Image source={pinOf(scheme, p.kind).image} style={{ width: pin, height: pin }} /></Pressable>; })}
            {tags.map(({ p, w: tw, side }) => <Pressable key={`${p.id}-${side}`} testID="tag" onPress={() => onSelect?.(p.id)} style={{ zIndex: 7, ...put(p, side === 'left' ? tw - TAG.at : TAG.at, TAG.h / 2) }}><Tag title={p.title} kind={p.kind} scheme={scheme} side={side} /></Pressable>)}
            {chosen && NAMED.has(chosen.kind) ? <View testID="chosen" style={{ zIndex: 10, ...put(chosen, TAG_ON.at, TAG_ON.h / 2), transform: [{ translateY: -5 }] }}><Tag title={chosen.title} kind={chosen.kind} scheme={scheme} on /></View> : null}
          </>
        )}
        {me ? <View style={{ zIndex: 9, ...put(me, 7, 7), width: 14, height: 14, borderRadius: 7, borderWidth: 2, borderColor: '#fff', backgroundColor: '#4285f4' }} /> : null}
      </View>
    </View>
  );
}
