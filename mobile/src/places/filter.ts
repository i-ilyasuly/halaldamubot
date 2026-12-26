import type { PlaceCategory } from '../api/client';
import { brandKey } from '../scanner/brands';
import type { PlaceDetail } from './store';

export type Category = 'all' | PlaceCategory;
export const CATEGORIES: Category[] = ['all', 'restaurant', 'store', 'manufacturer', 'other'];

/** Санат пен іздеу сөзі. «баханди» деп жазса да «Bahandi» табылады; атауы сәйкескендер бірінші тұрады. */
export function filterPlaces(list: PlaceDetail[], category: Category, query: string): PlaceDetail[] {
  const inCat = category === 'all' ? list : list.filter((p) => (p.category ?? 'other') === category);
  const words = query.trim().split(/\s+/).map(brandKey).filter(Boolean);
  if (!words.length) return inCat;
  const byTitle: PlaceDetail[] = [], byAddress: PlaceDetail[] = [];
  for (const p of inCat) {
    const title = brandKey(p.title);
    if (words.every((w) => title.includes(w))) { byTitle.push(p); continue; }
    const all = title + ' ' + brandKey(p.address ?? '');
    if (words.every((w) => all.includes(w))) byAddress.push(p);
  }
  return [...byTitle, ...byAddress];
}
