import type { PlaceCategory } from '../api/client';
import { PlaceTone } from './PlacesParts';

// Чатта табылған орындар → «Мекемелер» картасы (қарапайым ортақ күй).
export type PlaceDetail = { id: string; title: string; subtitle: string; cert: string; tone: PlaceTone; badge: string; lat?: number; lon?: number; address?: string; category?: PlaceCategory; tags?: string; dist?: string; image?: string; until?: string; m?: number }; // m — қашықтығы, метр
let current: PlaceDetail[] = [];
let picked = 0; // чатта басылған орын
/** Чаттан «Бәрін картадан көру» басылғанда: іздеу сөзі, санат және көрінетін аймақ. */
export type MapView = { query: string; category: 'all' | PlaceCategory; at?: { lat: number; lon: number; delta: number } };
let view: MapView | null = null;
let asked = false; // карта чаттан ашылды: сол көрініс бір рет көрсетіледі, келесі ашылғанда пайдаланушының өз орны
const subs = new Set<() => void>();
export const placesStore = {
  get: () => current,
  selected: () => picked,
  view: () => view,
  set: (v: PlaceDetail[], sel = 0, all: MapView | null = null) => { current = v; picked = sel; view = all; asked = !!all; subs.forEach((f) => f()); },
  /** Бет ашылғанда: чаттан келді ме (бір-ақ рет иә). */
  takeAsked: () => { const was = asked; asked = false; return was; },
  subscribe: (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; },
};
