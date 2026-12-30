import type { MapPoint } from './PlaceMap';

/** Бұдан алыс көріністе (мысалы, «Бүкіл Қазақстан» не облыс деңгейі) нүктелер санды кластерге бірігеді. */
export const CLUSTER_ZOOM = 10.5;
const CELL = 66; // экрандағы ұяшық өлшемі, dp

export type MapCluster = {
  id: string;
  lat: number;
  lon: number;
  count: number;
  activeCount: number;
  minLat: number;
  maxLat: number;
  minLon: number;
  maxLon: number;
  single?: MapPoint;
};

/** Mercator торы арқылы жақын нүктелерді кластерге топтау (O(N), сыртқы кітапханасыз). */
export function clusterPoints(points: MapPoint[], zoom: number): MapCluster[] {
  const world = 256 * 2 ** Math.max(1, zoom);
  const buckets = new Map<string, {
    gx: number; gy: number;
    sumLat: number; sumLon: number;
    minLat: number; maxLat: number; minLon: number; maxLon: number;
    count: number; activeCount: number; first: MapPoint;
  }>();

  for (const p of points) {
    const px = ((p.lon + 180) / 360) * world;
    const rad = (p.lat * Math.PI) / 180;
    const py = ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * world;
    const gx = Math.floor(px / CELL);
    const gy = Math.floor(py / CELL);
    const key = `${gx},${gy}`;
    const isAct = p.kind === 'active' || p.kind === 'soon' ? 1 : 0;
    const b = buckets.get(key);
    if (!b) {
      buckets.set(key, {
        gx, gy,
        sumLat: p.lat, sumLon: p.lon,
        minLat: p.lat, maxLat: p.lat, minLon: p.lon, maxLon: p.lon,
        count: 1, activeCount: isAct, first: p,
      });
    } else {
      b.sumLat += p.lat;
      b.sumLon += p.lon;
      if (p.lat < b.minLat) b.minLat = p.lat;
      if (p.lat > b.maxLat) b.maxLat = p.lat;
      if (p.lon < b.minLon) b.minLon = p.lon;
      if (p.lon > b.maxLon) b.maxLon = p.lon;
      b.count += 1;
      b.activeCount += isAct;
    }
  }

  const out: MapCluster[] = [];
  for (const b of buckets.values()) {
    out.push({
      id: b.count === 1 ? b.first.id : `c_${b.gx}_${b.gy}_${b.count}`,
      lat: b.sumLat / b.count,
      lon: b.sumLon / b.count,
      count: b.count,
      activeCount: b.activeCount,
      minLat: b.minLat,
      maxLat: b.maxLat,
      minLon: b.minLon,
      maxLon: b.maxLon,
      single: b.count === 1 ? b.first : undefined,
    });
  }
  return out;
}

/** Кластерді басқанда камера жақындайтын аймақ. */
export function clusterFocus(c: MapCluster): { lat: number; lon: number; delta: number } {
  const spanLat = (c.maxLat - c.minLat) * 1.5;
  const spanLon = (c.maxLon - c.minLon) * 1.5;
  const delta = Math.max(spanLat, spanLon, 0.045);
  return { lat: c.lat, lon: c.lon, delta: Math.min(delta, 2.5) };
}
