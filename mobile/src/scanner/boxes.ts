// Ұяшықтардың геометриясы: экран нүктелері, x/y — сол жақ үстіңгі бұрыш.
export type Box = { x: number; y: number; w: number; h: number };

export function iou(a: Box, b: Box): number {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x), h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
  if (w <= 0 || h <= 0) return 0;
  return (w * h) / (a.w * a.h + b.w * b.h - w * h);
}
export const inside = (b: Box, x: number, y: number) => x >= b.x && y >= b.y && x <= b.x + b.w && y <= b.y + b.h;
/** Екі рамка бір тауардікі ме: жақсы қабаттасады не бірінің ортасы екіншісінің ішінде әрі көлемі шамалас. */
export function sameThing(a: Box, b: Box): boolean {
  if (iou(a, b) > 0.35) return true;
  const ratio = (a.w * a.h) / (b.w * b.h);
  return ratio > 0.4 && ratio < 2.5 && inside(b, a.x + a.w / 2, a.y + a.h / 2) && inside(a, b.x + b.w / 2, b.y + b.h / 2);
}
