import { matchCity } from './cities';

/** Мекенжайдың айыратын бөлігі: ел, облыс, қала атауы алынады («ҚР, Қарағанды қаласы, Абай көшесі, 5.» → «Абай көшесі, 5»). */
export function shortAddress(full: string): string {
  const lines = full.replace(/\s*[\r\n]+\s*/g, ' ').trim().replace(/^(ҚР|РК|КР)\s*,\s*/i, '');
  let s = lines.replace(/^[^,:]*?(облысы|область|обл\.)\s*,\s*/i, '')
    .replace(/^(?:(?:город|г\.)\s*[^,:]+|[^,:]+?\s*(?:қаласы|қ-сы|қ\.))\s*[,:]\s*/i, '');
  const first = /^([^,:]+)[,:]\s*(.+)$/.exec(s);
  if (first && matchCity(first[1])) s = first[2];
  s = s.replace(/^[·•\s]+/, '').replace(/[.;,\s]+$/, '');
  return s || lines;
}

/** Филиал жазуы: «Шахтеров — ул. Шахтеров 82/3» → көшесі мен нүктенің атауы. */
export function branchParts(full: string): { street: string; name: string } {
  const s = shortAddress(full);
  const m = /^(.+?)\s+[—–-]\s+(.+)$/.exec(s);
  return m ? { street: m[2], name: m[1] } : { street: s, name: '' };
}

/** Бәрі бір желінің филиалдары ма: атаулары бірдей, мекенжайлары әртүрлі. */
export const sameBrand = (items: { kind: string; title: string }[]) =>
  items.length > 1 && items.every((it) => it.kind === 'company' && it.title.toLowerCase().replace(/[«»"'\s]/g, '') === items[0].title.toLowerCase().replace(/[«»"'\s]/g, ''));

export function metres(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const rad = Math.PI / 180, dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return Math.round(2 * 6371000 * Math.asin(Math.sqrt(h)));
}
