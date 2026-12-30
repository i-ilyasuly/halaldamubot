import type React from 'react';
import type { ViewProps } from 'react-native';
import { requireNativeView } from 'expo';
import { requireOptionalNativeModule, type NativeModule } from 'expo-modules-core';

export type OcrLine = { text: string; score: number; height: number; corners: number[] };
/** reader: fast = латын (ML Kit), deep = кирилл мен қазақша (PaddleOCR). */
export type OcrFrame = { reader: 'fast' | 'deep'; shot: number; width: number; height: number; ms: number; lines: OcrLine[] };
/** Google ML Kit STREAM_MODE трекерінің тауары: тұрақты trackingId ("m:...") + 0..1 координаттары. */
export type TrackedProduct = { id: string; l: number; t: number; r: number; b: number };
export type OcrProducts = { ms: number; width: number; height: number; items: TrackedProduct[] };
export type OverlayMeta = { id: string; tone: string; label: string; hidden: boolean };

declare class HalalOcr extends NativeModule<{
  onText: (f: OcrFrame) => void;
  onProducts: (p: OcrProducts) => void;
  onCrop: (c: { id: string; jpeg: string }) => void;
  onProblem: (p: { stage: string; message: string }) => void;
}> {
  start(): void;
  stop(): void;
  /** Натив 60 FPS оверлейдегі ұяшықтардың түсі, жазуы мен көрінуін жаңартады (координаттар нативте). */
  syncMeta(items: OverlayMeta[]): void;
  /** Жеке OCR бренд не жақыннан түсірілген тауар ұяшығын натив оверлейге орнатады (0..1). */
  setBox(id: string, l: number, t: number, r: number, b: number, fw: number, fh: number, ttlMs: number): void;
  drop(id: string): void;
  crop(id: string): void;
}

const mod = requireOptionalNativeModule<HalalOcr>('HalalOcr');
export type ScannerOverlayProps = ViewProps & { safeTop?: number };
/** 60–120 FPS натив Android Canvas оверлейі (вебте және модульсіз құрастыруда — null). */
export const ScannerOverlay: React.ComponentType<ScannerOverlayProps> | null =
  mod ? requireNativeView<ScannerOverlayProps>('HalalOcr') : null;

export default mod;
