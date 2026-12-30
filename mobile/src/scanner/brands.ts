// Қаптамадан оқылған жазуды ҚМДБ базасындағы бренд атауымен салыстыру (телефонның өзінде).
// Ереже қатаң: жалған «халал» шығарғаннан гөрі үндемеген дұрыс.
const MAP: Record<string, string> = {};
const put = (from: string, to: string) => [...from].forEach((c, i) => { MAP[c] = to.split(' ')[i].replace('_', ''); });
put('абвгдеёжзийклмнопрстуфхцчшщъыьэюя', 'a b v g d e e j z i i k l m n o p r s t u f h c ch sh sh _ y _ e yu ya');
put('әғқңөұүһі', 'a g k n o u u h i');
put('əäáğģñńóöúüūıíïýşšçqwx', 'a a a g g n n o o u u u i i i y sh sh ch k v ks');

/** Екі жазуды бір түрге келтіреді: «BAHANDI» = «Баханди», «Natige» = «Нәтиге». */
export function brandKey(s: string): string {
  let r = '';
  for (const c of s.toLowerCase()) r += MAP[c] ?? c;
  return r.replace(/[^a-z0-9]+/g, '').replace(/(.)\1+/g, '$1');
}

// Жай сөздер бренд деп саналмайды (базада дәл осындай атты мекемелер бар).
const GENERIC = new Set((
  'фабрика fabrika fabrica завод компания company продукт product айран ayran airan airany кефир kefir қаймақ qaimaq сүт sut milk молоко йогурт iogurt yogurt ' +
  'құлпынай клубника premium премиум halal халал хлеб нан чипсы chips kebab шашлык донер doner пицца pizza burger бургер кафе cafe coffee кофе sushi суши ' +
  'classic классик алғыс детское mango новинка сметана томат сыр масло колбаса сосиски товар акция sticks marshmallow gelatine мясо кумыс қымыз шубат ' +
  'тәтті tatti sweet fresh sabi baby original оригинал kazakhstan қазақстан алматы almaty астана astana'
).split(' ').map(brandKey));

export type BrandRow = { id?: string; title: string; status: string };
export type BrandIndex<T> = { rows: Map<string, T[]>; byLen: Map<number, string[]> };

export function buildBrands<T extends BrandRow>(list: T[], aliases?: Record<string, string[]>): BrandIndex<T> {
  const rows = new Map<string, T[]>();
  const add = (name: string, row: T) => {
    for (const part of name.split(/[,/]/)) {
      const k = brandKey(part);
      if (k.length < 4 || GENERIC.has(k)) continue;
      const have = rows.get(k);
      if (!have) rows.set(k, [row]); else if (!have.includes(row)) have.push(row);
    }
  };
  for (const row of list) {
    const quoted = [...row.title.matchAll(/[«"“]([^»"”]+)[»"”]/g)].map((m) => m[1]);
    for (const name of quoted.length ? quoted : [row.title.replace(/\(.*/, '')]) add(name, row);
    const bareId = row.id?.replace(/^c_|#.*$/g, '');
    if (bareId && aliases?.[bareId]) for (const extra of aliases[bareId]) add(extra, row);
  }
  // Ескірген жазбаның атауы басқа, қолданыстағы көп сөзді атаудың бір бөлігі болса (ABAYA ↔ Doner na Abaya),
  // қиылған маңдайшадан қате «мерзімі өткен» шықпауы үшін ол алынбайды.
  const inner = new Set<string>();
  for (const row of list) {
    if (row.status !== 'active') continue;
    for (const m of row.title.matchAll(/[«"“]([^»"”]+)[»"”]/g)) {
      const w = m[1].split(/[\s,/-]+/).filter(Boolean);
      if (w.length > 1) w.forEach((x) => inner.add(brandKey(x)));
    }
  }
  for (const [k, r] of rows) if (inner.has(k) && !r.some((x) => x.status === 'active')) rows.delete(k);
  const byLen = new Map<number, string[]>();
  for (const k of rows.keys()) byLen.set(k.length, [...(byLen.get(k.length) ?? []), k]);
  return { rows, byLen };
}

/** Айырмасы бір әріптен аспай ма. */
function oneOff(a: string, b: string): boolean {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  let x = a.length - 1, y = b.length - 1;
  while (x >= i && y >= i && a[x] === b[y]) { x--; y--; }
  return x - i <= 0 && y - i <= 0;
}

export type TextLine = { text: string; score: number; height: number; corners: number[] };
export type BrandHit = { key: string; exact: boolean; line: TextLine };

export function findBrands(lines: TextLine[], index: BrandIndex<BrandRow>): BrandHit[] {
  const hits: BrandHit[] = [];
  for (const line of lines) {
    if (line.score < 0.5) continue; // анық емес жолдан тек дәл атау алынады (төменде 0.6)
    const words = line.text.split(/[\s/|•.,:;!?"«»()©®]+/).filter(Boolean);
    const total = brandKey(words.join('')).length;
    let best: { key: string; exact: boolean } | null = null;
    for (let n = Math.min(4, words.length); n > 0; n--) {
      for (let i = 0; i + n <= words.length; i++) {
        const k = brandKey(words.slice(i, i + n).join(' '));
        // Ұзын сөйлемнің ішіндегі кездейсоқ сөз бренд емес: атау жолдың кемі жартысы болуы керек.
        if (k.length < 4 || /^\d+$/.test(k) || GENERIC.has(k) || k.length < 0.5 * total) continue;
        let c: { key: string; exact: boolean } | null = null;
        if (index.rows.has(k)) c = { key: k, exact: true };
        else if (line.score >= 0.6 && k.length >= 6 && k.length >= 0.9 * total) { // бір әріп қате — тек ұзын атауда, жол толық атау болса
          const near = [k.length - 1, k.length, k.length + 1].flatMap((len) => index.byLen.get(len) ?? []).filter((b) => oneOff(k, b));
          if (near.length === 1) c = { key: near[0], exact: false };
        }
        if (c && (!best || Number(c.exact) > Number(best.exact) || (c.exact === best.exact && c.key.length > best.key.length))) best = c;
      }
    }
    if (best) hits.push({ ...best, line });
  }
  const mid = (l: TextLine) => [(l.corners[0] + l.corners[4]) / 2, (l.corners[1] + l.corners[5]) / 2];
  // Бір қаптамадағы ірі атаудың жанындағы ұсақ сәйкестік алынбайды.
  const kept = hits.filter((a) => !hits.some((b) => {
    if (b.key === a.key || b.line.height * 0.55 <= a.line.height) return false;
    const [ax, ay] = mid(a.line), [bx, by] = mid(b.line);
    return Math.hypot(ax - bx, ay - by) < 5 * b.line.height;
  }));
  const out = new Map<string, BrandHit>();
  for (const h of kept) { const old = out.get(h.key); if (!old || (h.exact && !old.exact)) out.set(h.key, h); }
  return [...out.values()];
}
