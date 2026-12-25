import { requireOptionalNativeModule, type NativeModule } from 'expo-modules-core';

export type OcrLine = { text: string; score: number; height: number; corners: number[] };
export type OcrFrame = { width: number; height: number; ms: number; lines: OcrLine[] };
declare class HalalOcr extends NativeModule<{ onText: (f: OcrFrame) => void; onProblem: (p: { stage: string; message: string }) => void }> {
  start(): void;
  stop(): void;
  readFile(uri: string): Promise<OcrFrame>;
}
// Вебте және модульсіз құрастыруда — null.
export default requireOptionalNativeModule<HalalOcr>('HalalOcr');
