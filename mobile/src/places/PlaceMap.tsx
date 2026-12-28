import React from 'react';
import type { StatusKind } from '../theme/glyphs';
import { MapCanvas, MapSpec } from './PlacesParts';

export type MapPoint = { id: string; lat: number; lon: number; kind: StatusKind };
export type PlaceMapProps = {
  spec: MapSpec; // кілт/координат жоқта көрсетілетін стильдендірілген карта
  points: MapPoint[];
  me?: { lat: number; lon: number }; // орын табылмаса да картаны пайдаланушы тұрған жерден ашу
  only?: ReadonlySet<string>; // берілсе, тек осылар көрінеді (санат, іздеу)
  selected?: string;
  onSelect?: (id: string) => void;
  onTouch?: () => void; // пайдаланушы картаны қолымен жылжытты
  width: number | string;
  height: number;
  radius?: number;
  lite?: boolean; // чаттағы шағын карта: қозғалмайды
  focus?: { lat: number; lon: number; delta: number; n?: number; jump?: boolean }; // n өзгерсе, сол жерге қайта апарады; jump — ұшып емес, лезде
  topPadding?: number;
  // берілсе, карта барлық нүктені емес, осы жерді көрсетеді
  bottomPadding?: number; // төменгі парақ жауып тұрған биіктік (Google белгісі көрінуі керек)
};

// Веб (тек Figma салыстыру): әрқашан стильдендірілген карта. Нағыз карта — PlaceMap.native.tsx.
export function PlaceMap({ spec, width, height, radius, focus, lite }: PlaceMapProps) {
  if (!lite && typeof window !== 'undefined') (window as unknown as { mapFocus?: unknown }).mapFocus = focus; // камера қайда қарап тұрғанын тексеруге
  return <MapCanvas spec={spec} width={width} height={height} radius={radius} />;
}
