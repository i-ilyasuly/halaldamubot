/** Карта камерасы. Аймақпен (region) емес, орталық пен үлкейту деңгейімен беріледі: аймақ бұйрығы картаның өлшемі мен
 *  шеттеріне (padding) тәуелді, сол себепті бет жаңа ашылғанда камера жолда тоқтап, айдалада қалатын (Патша, 2026-12-27). */
export type Aim = { lat: number; lon: number; dLat: number; dLon: number };

/** Барлық нүкте шеттеріне тығылмай сыятын аймақ. */
export function aimAt(points: { lat: number; lon: number }[]): Aim {
  const lats = points.map((p) => p.lat), lons = points.map((p) => p.lon);
  const [a, b, c, d] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  return { lat: (a + b) / 2, lon: (c + d) / 2, dLat: Math.max((b - a) * 1.6, 0.006), dLon: Math.max((d - c) * 1.6, 0.006) };
}

/** dLat × dLon градус ашық көрінетін w × h dp терезеге түгел сыятын үлкейту деңгейі. */
export function zoomFor(a: Aim, w: number, h: number): number {
  const across = Math.log2((Math.max(w, 80) * 360) / (256 * a.dLon));
  const down = Math.log2((Math.max(h, 80) * 360 * Math.cos((a.lat * Math.PI) / 180)) / (256 * a.dLat));
  return Math.max(3, Math.min(18, across, down));
}

/** Камера нысанадан ауытқып кетті ме: терезенің оннан бірінен артық жылжыса не жарты деңгейден артық кішірейсе. */
export function strayed(aim: Aim, zoom: number, now: { center?: { latitude: number; longitude: number }; zoom?: number } | null | undefined): boolean {
  if (!now?.center) return false;
  return Math.abs(now.center.latitude - aim.lat) > aim.dLat * 0.1 || Math.abs(now.center.longitude - aim.lon) > aim.dLon * 0.1 || (typeof now.zoom === 'number' && Math.abs(now.zoom - zoom) > 0.5);
}
