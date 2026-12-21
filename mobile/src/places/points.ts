// Координаты бар орындарды карта нүктелеріне айналдырады (тізім нөмірі сақталуы үшін бәрінде координат болуы керек).
export function toPoints(list: { id: string; lat?: number; lon?: number }[]) {
  return list.every((p) => typeof p.lat === 'number' && typeof p.lon === 'number')
    ? list.map((p) => ({ id: p.id, lat: p.lat as number, lon: p.lon as number }))
    : [];
}
