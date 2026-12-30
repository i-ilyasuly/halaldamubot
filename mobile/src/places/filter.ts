import type { PlaceCategory } from '../api/client';
import { brandKey } from '../scanner/brands';
import type { PlaceDetail } from './store';

export type Category = 'all' | PlaceCategory;
export const CATEGORIES: Category[] = ['all', 'restaurant', 'store', 'manufacturer', 'other'];

/** Тағам мен қызмет түрлерінің қос тілді синоним топтары: «суши» → ролл/япон, «донер» → шаурма/кебаб. */
const FOOD_GROUPS: string[][] = [
  ['суши', 'ролл', 'sushi', 'roll', 'япон', 'сет'],
  ['пицца', 'pizza', 'пиццер'],
  ['донер', 'донар', 'doner', 'шаурма', 'шаверма', 'тантуни', 'кебаб', 'kebab', 'гиро'],
  ['бургер', 'burger', 'фастфуд', 'fastfood', 'чизбургер', 'фри'],
  ['торт', 'кондитер', 'тәтті', 'выпечк', 'десерт', 'пирог', 'пирож', 'бәліш', 'cake', 'bakery', 'пекарн', 'булоч'],
  ['самса', 'тандыр', 'нан', 'пекарн', 'бәліш', 'выпечк', 'хлеб'],
  ['ет', 'мяс', 'шұжық', 'колбас', 'қасап', 'стейк', 'қазы', 'фарш', 'құс', 'тауық', 'куриц', 'птиц'],
  ['сүт', 'молоч', 'молок', 'ірімшік', 'сыр', 'айран', 'қаймақ', 'йогурт', 'балмұздақ', 'морожен'],
  ['шұжық', 'колбас', 'сосиск', 'сардельк', 'ветчин', 'деликатес'],
  ['шашлык', 'кәуап', 'гриль', 'мангал', 'барбекю', 'bbq', 'қақталған'],
  ['палау', 'плов', 'лағман', 'лагман', 'манты', 'мәнті', 'сорпа', 'шайхана', 'чайхана', 'асхана', 'столов', 'кафе', 'мейрамхана', 'ресторан'],
  ['кофе', 'coffee', 'кофейн', 'шай', 'чай'],
  ['жартылай', 'полуфабрикат', 'пельмен', 'тұшпара', 'вареник', 'котлет', 'манты'],
];

const SYN_MAP: { keys: string[] }[] = FOOD_GROUPS.map((g) => ({ keys: g.map(brandKey).filter(Boolean) }));

function expandWord(w: string): string[] {
  const out = new Set<string>([w]);
  for (const group of SYN_MAP) {
    if (group.keys.some((k) => w === k || (w.length >= 3 && k.startsWith(w)) || (k.length >= 3 && w.startsWith(k)))) {
      for (const k of group.keys) out.add(k);
    }
  }
  return [...out];
}

export const isPlaceActive = (p: PlaceDetail) => p.tone === 'halal' || p.tone === 'warn';

/** Санат, белсенділік және іздеу сөзі. «баханди», «суши», «донер», «торт» — атауы, тағамы не мекенжайы бойынша табылады. */
export function filterPlaces(list: PlaceDetail[], category: Category, query: string, activeOnly = false): PlaceDetail[] {
  const base = activeOnly ? list.filter(isPlaceActive) : list;
  const inCat = category === 'all' ? base : base.filter((p) => (p.category ?? 'other') === category);
  const words = query.trim().split(/\s+/).map(brandKey).filter(Boolean);
  if (!words.length) return inCat;
  const expanded = words.map(expandWord);
  const byTitle: PlaceDetail[] = [], byTags: PlaceDetail[] = [], byAddress: PlaceDetail[] = [];
  for (const p of inCat) {
    const title = brandKey(p.title);
    if (words.every((w) => title.includes(w))) { byTitle.push(p); continue; }
    const tagBag = title + ' ' + brandKey(p.tags ?? '');
    if (expanded.every((alts) => alts.some((a) => tagBag.includes(a)))) { byTags.push(p); continue; }
    const all = tagBag + ' ' + brandKey(p.address ?? '');
    if (words.every((w) => all.includes(w))) byAddress.push(p);
  }
  return [...byTitle, ...byTags, ...byAddress];
}
