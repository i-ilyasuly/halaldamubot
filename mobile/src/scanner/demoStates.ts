import { ScanItem, Rect4 } from './ScanParts';

// Figma «Сканер» 1–9 күйлерінің деректері (тек веб-салыстыру үшін, ?demo=scan-N).
// Фон «өнім» плейсхолдерлері де осында: [x, y, w, h, түс индексі].
export type DemoPh = { r: Rect4; ci: number; qr?: boolean };
export type DemoState = { ph: DemoPh[]; items: ScanItem[]; ghost?: boolean };

const R = (x: number, y: number, w: number, h: number): Rect4 => ({ x, y, w, h });
const card = (title: string, subtitle: string, tone: any, markerText: string, num?: number, kind?: 'product' | 'place') => ({ title, subtitle, tone, markerText, num, kind });

export const demoStates: Record<number, DemoState> = {
  1: { ph: [], items: [] },
  2: { ph: [{ r: R(125, 210, 120, 160), ci: 0 }], ghost: true, items: [{ id: 's', frame: R(115, 200, 140, 180), tone: 'searching', label: 'Іздеп жатыр...' }] },
  3: { ph: [{ r: R(125, 200, 120, 160), ci: 0 }], items: [{ id: 'a', frame: R(115, 190, 140, 180), tone: 'halal', label: 'Халал', card: card('Рахат шоколады', '«Рахат» АҚ', 'halal', 'Халал') }] },
  4: { ph: [{ r: R(55, 200, 110, 150), ci: 0 }, { r: R(225, 240, 105, 140), ci: 1 }], items: [
    { id: 'a', frame: R(45, 190, 130, 170), tone: 'halal', label: '1 · Халал', card: card('Рахат шоколады', '«Рахат» АҚ', 'halal', 'Халал', 1) },
    { id: 'b', frame: R(215, 230, 125, 160), tone: 'halal', label: '2 · Халал', card: card('Алтын Дән ұны', '«Алтын Дән» ЖШС', 'halal', 'Халал', 2) } ] },
  5: { ph: [{ r: R(136, 230, 120, 120), ci: 0, qr: true }], items: [{ id: 'a', frame: R(126, 220, 140, 140), tone: 'halal', label: 'Халал', card: card('«Ұлан» кафесі', 'Мекеме · Алматы, Абай даңғ. 12', 'halal', 'Халал', undefined, 'place') }] },
  6: { ph: [{ r: R(30, 190, 100, 140), ci: 0 }, { r: R(150, 260, 100, 130), ci: 2 }, { r: R(268, 200, 95, 140), ci: 3 }], items: [
    { id: 'a', frame: R(20, 180, 120, 160), tone: 'halal', label: '1 · Халал', card: card('Рахат шоколады', '«Рахат» АҚ', 'halal', 'Халал', 1) },
    { id: 'b', frame: R(140, 250, 120, 150), tone: 'expired', label: '2 · Мерзімі өткен', card: card('Рахат-Нан печеньесі', '«Рахат-Нан» ЖК', 'expired', 'Мерзімі өткен', 2) },
    { id: 'c', frame: R(258, 190, 115, 160), tone: 'missing', label: 'Базада жоқ' } ] },
  7: { ph: [{ r: R(18, 170, 85, 120), ci: 0 }, { r: R(110, 250, 85, 120), ci: 2 }, { r: R(205, 175, 85, 120), ci: 1 }, { r: R(298, 255, 75, 110), ci: 3 }], items: [
    { id: 'a', frame: R(8, 160, 105, 140), tone: 'halal', label: '1 · Халал', card: card('Рахат шоколады', '«Рахат» АҚ', 'halal', 'Халал', 1) },
    { id: 'b', frame: R(100, 240, 105, 140), tone: 'soon', label: '2 · Таяу', card: card('Рахат-Нан печеньесі', '«Рахат-Нан» ЖК', 'soon', 'Мерзімі таяу', 2) },
    { id: 'c', frame: R(195, 165, 105, 140), tone: 'halal', label: '3 · Халал', card: card('Алтын Дән ұны', '«Алтын Дән» ЖШС', 'halal', 'Халал', 3) },
    { id: 'd', frame: R(288, 245, 95, 130), tone: 'missing', label: 'Жоқ' } ] },
  8: { ph: [{ r: R(125, 200, 120, 160), ci: 3 }], items: [{ id: 'a', frame: R(115, 190, 140, 180), tone: 'missing', label: 'Базада жоқ' }] },
  9: { ph: [{ r: R(125, 200, 120, 160), ci: 2 }], items: [{ id: 'a', frame: R(115, 190, 140, 180), tone: 'expired', label: 'Мерзімі өткен', card: card('Рахат-Нан печеньесі', '«Рахат-Нан» ЖК', 'expired', 'Мерзімі өткен') }] },
};
