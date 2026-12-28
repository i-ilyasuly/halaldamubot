import { kindOf } from '../components/AnswerCard';
import type { MapPoint } from './PlaceMap';
import type { PlaceTone } from './PlacesParts';

// Координаты бар орындарды карта нүктелеріне айналдырады (тізім нөмірі сақталуы үшін бәрінде координат болуы керек).
export function toPoints(list: { id: string; title: string; lat?: number; lon?: number; tone: PlaceTone }[]): MapPoint[] {
  return list.every((p) => typeof p.lat === 'number' && typeof p.lon === 'number')
    ? list.map((p) => ({ id: p.id, title: p.title, lat: p.lat as number, lon: p.lon as number, kind: kindOf(p.tone) }))
    : [];
}
