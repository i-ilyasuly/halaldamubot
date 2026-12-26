import type { PlaceCategory } from '../api/client';
import { PlaceTone } from './PlacesParts';

// Чатта табылған орындар → «Мекемелер» картасы (қарапайым ортақ күй).
export type PlaceDetail = { id: string; title: string; subtitle: string; cert: string; tone: PlaceTone; badge: string; lat?: number; lon?: number; address?: string; category?: PlaceCategory; dist?: string; image?: string; until?: string };
let current: PlaceDetail[] = [];
let picked = 0; // чатта басылған орын
const subs = new Set<() => void>();
export const placesStore = {
  get: () => current,
  selected: () => picked,
  set: (v: PlaceDetail[], sel = 0) => { current = v; picked = sel; subs.forEach((f) => f()); },
  subscribe: (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; },
};
