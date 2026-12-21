import { PlaceTone } from './PlacesParts';

// Чатта табылған орындар → «Мекемелер» картасы (қарапайым ортақ күй).
export type PlaceDetail = { id: string; title: string; subtitle: string; cert: string; tone: PlaceTone; badge: string; lat?: number; lon?: number; address?: string };
let current: PlaceDetail[] = [];
const subs = new Set<() => void>();
export const placesStore = {
  get: () => current,
  set: (v: PlaceDetail[]) => { current = v; subs.forEach((f) => f()); },
  subscribe: (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; },
};
