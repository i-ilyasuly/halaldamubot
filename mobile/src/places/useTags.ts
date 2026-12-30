import { useMemo } from 'react';
import type { MapPoint } from './PlaceMap';
import { NAMED } from './Tag';
import { boxOf, layTags, project, TAG_ON, tagOf, TagSide, View } from './tags';

export type TagAt = { p: MapPoint; w: number; side: TagSide };
const FREE = 14; // өз орнының көк нүктесі ашық тұрады
const rankOf = (kind: MapPoint['kind']) => (kind === 'active' ? 0 : kind === 'soon' ? 1 : 2);

/** Қай мекеменің атауы жазылатыны: белсенділер мен көрініс ортасына жақыны бірінші кезекте орналасады. */
export function useTags({ points, only, me, selected, view, w, h, lite }: { points: MapPoint[]; only?: ReadonlySet<string>; me?: { lat: number; lon: number }; selected?: string; view: View | null; w: number; h: number; lite?: boolean }): { tags: TagAt[]; chosen?: MapPoint } {
  const chosen = useMemo(() => (selected ? points.find((p) => p.id === selected) : undefined), [points, selected]);
  const { lat, lon, zoom, heading = 0 } = view ?? { lat: 0, lon: 0, zoom: 0 };
  const tags = useMemo(() => {
    if (!zoom) return [];
    const at = project({ lat, lon, zoom, heading });
    // Қазіргі экран ортасына (0, 0) жақын әрі белсенді мекемелер атау орнын бірінші алады.
    const spots = points
      .filter((p) => p !== chosen && (!only || only.has(p.id)))
      .map((p) => ({ p, id: p.id, ...at(p), w: NAMED.has(p.kind) ? tagOf(p.title).w : 0 }))
      .sort((a, b) => rankOf(a.p.kind) - rankOf(b.p.kind) || Math.hypot(a.x, a.y) - Math.hypot(b.x, b.y));
    const keep: Parameters<typeof layTags>[1] = [];
    if (me) { const m = at(me); keep.push([m.x - FREE, m.y - FREE, m.x + FREE, m.y + FREE]); }
    if (chosen) keep.push(boxOf({ id: chosen.id, ...at(chosen), w: NAMED.has(chosen.kind) ? tagOf(chosen.title, true).w : TAG_ON.h }, TAG_ON));
    const laid = layTags(spots, keep, lite ? [4 - w / 2, 0, w / 2 - 4, 0] : undefined);
    // Экраннан жан-жағына асыра беріледі: карта аз жылжығанда жаңа белгі салудың керегі болмайды. Ортасындағылар бірінші.
    const out = lite ? 0.5 : 1.1;
    return spots.flatMap((s) => {
      const side = laid.get(s.id);
      return side && Math.abs(s.x) < w * out + s.w && Math.abs(s.y) < h * out ? [{ p: s.p, w: s.w, side }] : [];
    });
  }, [points, only, me, chosen, lat, lon, zoom, heading, w, h, lite]);
  return { tags, chosen };
}
