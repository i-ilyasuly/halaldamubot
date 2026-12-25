import { requireOptionalNativeModule, type NativeModule } from 'expo-modules-core';

export type OcrLine = { text: string; score: number; height: number; corners: number[] };
/** reader: fast = латын (ML Kit), deep = кирилл мен қазақша (PaddleOCR). */
export type OcrFrame = { reader: 'fast' | 'deep'; shot: number; width: number; height: number; ms: number; lines: OcrLine[] };
/** Бақылаудағы ұяшықтардың жаңа орталары: at = [x0, y0, x1, y1…], кадрдың 0..1 үлесі. */
export type OcrMove = { width: number; height: number; ids: string[]; at: number[]; lost: string[] };
/** Табылған тауарлар: [сол, үст, оң, аст], 0..1. */
export type OcrProducts = { shot: number; ms: number; width: number; height: number; boxes: number[][] };
declare class HalalOcr extends NativeModule<{ onText: (f: OcrFrame) => void; onMove: (m: OcrMove) => void; onProducts: (p: OcrProducts) => void; onCrop: (c: { id: string; jpeg: string }) => void; onProblem: (p: { stage: string; message: string }) => void }> {
  start(): void;
  stop(): void;
  /** Жазуды бақылауға алады: box = [ортасы x, y, ені, биіктігі], 0..1. Таппаса, false. */
  follow(id: string, shot: number, box: number[]): boolean;
  drop(id: string): void;
  crop(id: string, w: number, h: number): void;
}
// Вебте және модульсіз құрастыруда — null.
export default requireOptionalNativeModule<HalalOcr>('HalalOcr');
