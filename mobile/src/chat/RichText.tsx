import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Linking, Pressable, ScrollView, Text, TextStyle, useWindowDimensions, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { Icon } from '../components/Icon';
import { Status } from '../components/Status';
import { t } from '../i18n';
import { dimmed } from '../theme/motion';
import { useHue } from '../theme/hue';
import { STATUS } from '../theme/status';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { kindAfter, MARK, MARK_CHAR, SOURCE_MARK, wholeStatus } from './marks';
import { CELL, gapBetween, gridOf, HEAD, LIST, statusWidth } from './answerStyle';
import { useTextSize } from './textSize';

// Телеграм боттың Rich HTML жауабын қосымшада көрсету (сыртқы кітапханасыз).
export type Node = { tag: string; attrs: Record<string, string>; children: (Node | string)[]; full?: Node };
const VOID = new Set(['br', 'hr', 'img']);
const ENT: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'", apos: "'", nbsp: ' ' };
const decode = (s: string) => s.replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (m, e: string) => {
  if (ENT[e] !== undefined) return ENT[e];
  if (e[0] === '#') { const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10); return n > 0 && n < 0x110000 ? String.fromCodePoint(n) : m; }
  return m;
});

export function parseHtml(html: string): Node {
  const root: Node = { tag: 'root', attrs: {}, children: [] };
  const stack: Node[] = [root];
  const re = /<\/?([a-zA-Z][a-zA-Z0-9-]*)((?:\s+[^<>]*?)?)\s*\/?>/g;
  let last = 0, m: RegExpExecArray | null;
  const text = (s: string) => { if (s) stack[stack.length - 1].children.push(decode(s)); };
  while ((m = re.exec(html))) {
    text(html.slice(last, m.index));
    last = re.lastIndex;
    const tag = m[1].toLowerCase();
    if (m[0].startsWith('</')) {
      const i = stack.map((n) => n.tag).lastIndexOf(tag);
      if (i > 0) stack.length = i;
      continue;
    }
    const attrs: Record<string, string> = {};
    for (const a of m[2].matchAll(/([a-zA-Z-]+)\s*=\s*"([^"]*)"/g)) attrs[a[1].toLowerCase()] = decode(a[2]);
    const node: Node = { tag, attrs, children: [] };
    stack[stack.length - 1].children.push(node);
    if (!VOID.has(tag) && !m[0].endsWith('/>')) stack.push(node);
  }
  // Жазылып жатқан жауаптың соңында жартылай тег болуы мүмкін — оны көрсетпейміз.
  text(html.slice(last).replace(/<[^>]*$/, ''));
  return root;
}

const BLOCK = new Set(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'blockquote', 'pre', 'table', 'details', 'hr', 'div']);
// memo: хабарлама жіберілген сәтте ескі жауаптар қайта салынбайды, қимыл бірқалыпты өтеді.
export const RichText = React.memo(function RichText({ html }: { html: string }) {
  const tree = useMemo(() => parseHtml(html), [html]);
  return <Blocks nodes={tree.children} root />;
});

// Ағынды жауап: сервер мәтінді бөлшектеп береді, ал экранда әріптеп бірқалыпты шығады.
export function StreamingText({ html, live, onDone }: { html: string; live: boolean; onDone?: () => void }) {
  const tree = useMemo(() => parseHtml(html), [html]);
  const total = useMemo(() => textLength(tree), [tree]);
  const [shown, setShown] = useState(0);
  const target = useRef(total);
  const liveRef = useRef(live);
  useEffect(() => {
    target.current = total;
    liveRef.current = live;
  }, [total, live]);
  const done = !live && shown >= total;
  useEffect(() => {
    if (done) return;
    // Артта қалған сайын жылдамырақ, бірақ секірмейді (секундына 30 қадам). Дайын мәтін ~0,4 секундта толық шығады.
    const timer = setInterval(() => {
      setShown((n) => {
        if (n >= target.current) {
          if (!liveRef.current) clearInterval(timer);
          return n;
        }
        return Math.min(target.current, n + Math.max(4, Math.ceil((target.current - n) / 6)));
      });
    }, 33);
    return () => clearInterval(timer);
  }, [done]);
  useEffect(() => { if (done) onDone?.(); }, [done]); // eslint-disable-line react-hooks/exhaustive-deps
  return <Blocks nodes={cut(tree, { left: shown }).children} root />;
}

const textLength = (n: Node | string): number => (typeof n === 'string' ? n.length : n.tag === 'br' || n.tag === 'hr' ? 1 : n.children.reduce<number>((s, k) => s + textLength(k), 0));

// Ағаштың алғашқы `left` таңбасын ғана қалдырады (тегтер бұзылмайды).
function cut(n: Node, budget: { left: number }): Node {
  const children: (Node | string)[] = [];
  for (const k of n.children) {
    if (budget.left <= 0) break;
    if (typeof k === 'string') { children.push(k.slice(0, budget.left)); budget.left -= k.length; }
    else if (k.tag === 'br' || k.tag === 'hr') { children.push(k); budget.left -= 1; }
    else if (k.tag === 'table') children.push(cutTable(k, budget));
    else {
      const part = cut(k, budget);
      // «Дереккөз:» сөзі жартылай жазылған сәтте көрсетілмейді: ол сөз емес, телескоп болып шығады.
      if (budget.left <= 0 && k.tag === 'p' && !isSource(part) && (isSource(k) || LABELS.some((w) => w.startsWith(plainOf(k).trim().toLowerCase())))) break;
      children.push(part);
    }
  }
  return { ...n, children };
}

// Кесте әріптеп емес, жолдап шығады: бағандардың ені толық кестеден алынады, сондықтан жазылып жатқанда секірмейді.
function cutTable(n: Node, budget: { left: number }): Node {
  const rows: Node[] = [];
  for (const tr of nodesOf(n, ['tr'])) {
    if (budget.left <= 0) break;
    rows.push(tr);
    budget.left -= textLength(tr);
  }
  return { ...n, children: rows, full: n };
}

// Қатар тұрған абзацтар мен тақырыптар бір Text болады: белгілеу (select) арасынан үзілмей өтеді.
const FLOW = new Set(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']);
const hasBox = (n: Node): boolean => n.children.some((k) => typeof k !== 'string' && ((BLOCK.has(k.tag) && k.tag !== 'p') || hasBox(k)));
const flows = (n: Node | string) => typeof n === 'string' || !BLOCK.has(n.tag) || (FLOW.has(n.tag) && !hasBox(n));

/** Блоктардың арасы answerStyle.ts кестесінен алынады. root — жауаптың өзі (кесте мәтіннен екі жағына 8 dp шығып тұрады). */
function Blocks({ nodes, style, root }: { nodes: (Node | string)[]; style?: TextStyle; root?: boolean }) {
  const { c } = useTheme();
  const S = useTextSize();
  const out: React.ReactNode[] = [];
  let parts: React.ReactNode[] = [];
  let run: (Node | string)[] = [];
  let before: Node | null = null;     // алдыңғы блок
  let top = 0;                        // жиналып жатқан мәтіннің үстіндегі бос орын
  const add = (node: React.ReactNode, n: Node) => {
    const gap = before ? gapBetween(before, n) : 0;
    if (parts.length) parts.push('\n', <Text key={`g${parts.length}`} style={{ fontSize: Math.min(6, gap), lineHeight: gap }}>{'\n'}</Text>);
    else top = gap;
    parts.push(node);
    before = n;
  };
  const flushRun = () => {
    const plain = run.map((n) => (typeof n === 'string' ? n : n.tag === 'br' ? '\n' : 'x')).join('').trim();
    if (plain) add(<Text key={`r${parts.length}`}>{trim(run).map((n, i) => <Inline key={i} n={n} />)}</Text>, P);
    run = [];
  };
  const flush = () => {
    flushRun();
    if (parts.length) out.push(<Text key={out.length} selectable selectionColor={c.select} style={[S.LINE, { color: c.textPrimary, marginTop: top }, style]}>{parts}</Text>);
    parts = [];
  };
  for (const n of nodes) {
    if (!flows(n)) {
      flush();
      const block = n as Node;
      out.push(<View key={out.length} style={{ marginTop: before ? gapBetween(before, block) : 0, marginHorizontal: root && block.tag === 'table' ? -8 : 0 }}><Block n={block} style={style} /></View>);
      before = block;
      continue;
    }
    if (typeof n === 'string' || !BLOCK.has(n.tag)) { run.push(n); continue; }
    flushRun();
    const src = isSource(n);
    const words = trim(src ? unlabel(n.children.map(noSite)) : n.children).map((k, i) => <Inline key={i} n={k} />);
    add(<Text key={`p${parts.length}`} style={n.tag === 'p' ? (src ? [S.SOURCE, { color: c.textSecondary }] : undefined) : S.HEAD[n.tag]}>{src ? <Text style={{ fontFamily: 'MarksCert', fontSize: 14 * S.z }}>{SOURCE_MARK}</Text> : null}{src ? '\u00a0' : null}{words}</Text>, n);
  }
  flush();
  return <View>{out}</View>;
}
const P: Node = { tag: 'p', attrs: {}, children: [] };
/** «Дереккөз: …» жолы: жауаптың өзі емес, анықтама, сондықтан кіші әрі бозғылт (Патша, 2026-12-27). */
const LABELS = ['дереккөз:', 'дереккөздер:', 'источник:', 'источники:'];
const LABEL = /^\s*(дереккөз|источник)[а-яәіңғүұқөһ]*\s*:\s*/i;
const isSource = (n: Node) => LABEL.test(plainOf(n));
/** «Дереккөз:» сөзі жазылмайды, орнында телескоп тұрады; сілтемелері қалады. */
function unlabel(nodes: (Node | string)[]): (Node | string)[] {
  let left = LABEL.exec(nodes.map((k) => (typeof k === 'string' ? k : plainOf(k))).join(''))?.[0].length ?? 0;
  const cut = (k: Node | string): Node | string => {
    if (!left) return k;
    if (typeof k !== 'string') return { ...k, children: k.children.map(cut) };
    const n = Math.min(left, k.length);
    left -= n;
    return k.slice(n);
  };
  return nodes.map(cut);
}

/** Сілтеменің артындағы «(fatua.kz)» керек емес: сайты сілтеменің өзінде тұр (Патша, 2026-12-28). Бұрынғы чаттарда да жасырылады. */
const noSite = (k: Node | string) => (typeof k === 'string' ? k.replace(/\s*\((?:https?:\/\/)?[\w-]+(?:\.[\w-]+)+\/?\)/g, '') : k);

function trim(run: (Node | string)[]) {
  const r = [...run];
  if (typeof r[0] === 'string') r[0] = r[0].replace(/^\s+/, '');
  const l = r.length - 1;
  if (l >= 0 && typeof r[l] === 'string') r[l] = (r[l] as string).replace(/\s+$/, '');
  return r;
}

/** Сөйлем ішіндегі ✅ ⚠ ❌ — Iconsax белгісі, өз түсімен. Өзінен кейінгі сөзден бөлініп, жеке жолда қалмайды. */
function Marks({ s }: { s: string }) {
  const { scheme } = useTheme();
  const parts = s.split(MARK); // [мәтін, белгі, мәтін, белгі, …]
  if (parts.length === 1) return <>{s}</>;
  return (
    <>
      {parts.map((p, i) => {
        if (i % 2 === 0) return p;
        const kind = kindAfter(p, parts[i + 1]);
        const [family, char] = MARK_CHAR[kind];
        return <React.Fragment key={i}><Text style={{ fontFamily: family, color: STATUS[scheme][kind].icon }}>{char}</Text>{'\u00a0'}</React.Fragment>;
      })}
    </>
  );
}

function Inline({ n }: { n: Node | string }) {
  const { c } = useTheme();
  const S = useTextSize();
  if (typeof n === 'string') return <Marks s={n} />;
  if (n.tag === 'br') return <>{'\n'}</>;
  const kids = n.children.map((k, i) => <Inline key={i} n={k} />);
  switch (n.tag) {
    case 'b': case 'strong': return <Text style={{ fontFamily: font.medium }}>{kids}</Text>;
    case 'i': case 'em': case 'cite': return <Text style={{ fontStyle: 'italic' }}>{kids}</Text>;
    case 'u': return <Text style={{ textDecorationLine: 'underline' }}>{kids}</Text>;
    case 's': case 'del': return <Text style={{ textDecorationLine: 'line-through' }}>{kids}</Text>;
    case 'code': return <Text style={{ fontFamily: 'monospace', fontSize: S.CODE.fontSize, color: c.codeText, backgroundColor: c.bgSurface }}><Text style={{ fontSize: 6 }}>{'\u00a0'}</Text>{kids}<Text style={{ fontSize: 6 }}>{'\u00a0'}</Text></Text>;
    case 'a': {
      const url = n.attrs.href ?? '';
      const ok = /^(https?:|tel:|tg:)/i.test(url);
      return <Text onPress={ok ? () => { Linking.openURL(url).catch(() => {}); } : undefined} style={ok ? { color: c.link } : undefined}>{kids}{ok && /^https?:/i.test(url) ? '\u00a0↗' : ''}</Text>;
    }
    default: return <>{kids}</>;
  }
}

const nodesOf = (n: Node, tags: string[]): Node[] => n.children.flatMap((k) => (typeof k === 'string' ? [] : tags.includes(k.tag) ? [k] : nodesOf(k, tags)));

function Block({ n, style }: { n: Node; style?: TextStyle }) {
  const { c } = useTheme();
  const S = useTextSize();
  if (n.tag === 'hr') return <View style={{ height: 1, backgroundColor: c.answerLine }} />;
  if (n.tag in HEAD) return <Blocks nodes={n.children} style={S.HEAD[n.tag]} />;
  if (n.tag === 'ul' || n.tag === 'ol') return <List n={n} style={style} />;
  if (n.tag === 'blockquote') {
    return (
      <View style={{ paddingLeft: 16 }}>
        <View style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 4, borderRadius: 2, backgroundColor: c.answerLine }} />
        <Blocks nodes={n.children} style={style} />
      </View>
    );
  }
  if (n.tag === 'pre') return <Code n={n} />;
  if (n.tag === 'table') return <Table n={n} />;
  if (n.tag === 'details') return <Details n={n} />;
  return <Blocks nodes={n.children} style={style} />;
}

// Белгі мәтіннің сол жағында бөлек тұрады, мәтіннің келесі жолдары өзінің басымен тураланады.
function List({ n, style, depth = 0 }: { n: Node; style?: TextStyle; depth?: number }) {
  const { c } = useTheme();
  const { fontScale } = useWindowDimensions();
  const S = useTextSize();
  const items = n.children.filter((k): k is Node => typeof k !== 'string' && k.tag === 'li');
  const start = parseInt(n.attrs.start ?? '1', 10) || 1;
  const maxDigits = String(start + Math.max(0, items.length - 1)).length;
  const indent = n.tag === 'ol'
    ? Math.max(LIST.indent, Math.ceil((maxDigits * 10 + 14) * fontScale * S.z))
    : LIST.indent;
  const isList = (k: Node | string | undefined): k is Node => typeof k === 'object' && (k.tag === 'ul' || k.tag === 'ol');
  return (
    <View>
      {items.map((li, i) => {
        const inner = li.children.filter((k) => !isList(k)), nested = li.children.filter(isList);
        const after = i > 0 && items[i - 1].children.some(isList) ? LIST.nested : 0;
        return (
          <View key={i} style={{ paddingLeft: indent, marginTop: after }}>
            {n.tag === 'ol'
              ? <Text style={[S.LINE, style, { position: 'absolute', left: indent - LIST.number - 44, top: 0, width: 44, textAlign: 'right', color: c.textPrimary }]}>{start + i}.</Text>
              : <View style={{ position: 'absolute', left: LIST.dotX - LIST.dot / 2, top: (LIST.dotY - LIST.dot / 2) * fontScale * S.z, width: LIST.dot, height: LIST.dot, borderRadius: LIST.dot, backgroundColor: c.textPrimary }} />}
            <Blocks nodes={inner} style={style} />
            {nested.map((k, j) => <View key={j} style={{ marginTop: LIST.nested, marginLeft: LIST.deeper - indent }}><List n={k} style={style} depth={depth + 1} /></View>)}
          </View>
        );
      })}
    </View>
  );
}

const plainOf = (n: Node | string): string => (typeof n === 'string' ? n : n.tag === 'br' ? '\n' : n.children.map(plainOf).join(''));

function Code({ n }: { n: Node }) {
  const { c } = useTheme();
  const S = useTextSize();
  const hue = useHue();
  const [done, setDone] = useState(false);
  useEffect(() => { if (!done) return; const timer = setTimeout(() => setDone(false), 1200); return () => clearTimeout(timer); }, [done]);
  const text = plainOf(n).replace(/^\n+|\s+$/g, '');
  const inner = n.children.find((k): k is Node => typeof k !== 'string' && k.tag === 'code');
  const lang = /language-([\w+-]+)/.exec(inner?.attrs.class ?? '')?.[1] ?? '';
  return (
    <View style={{ borderRadius: 12, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface, overflow: 'hidden' }}>
      <View style={{ height: 32, paddingLeft: 12, paddingRight: 4, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomWidth: 1, borderBottomColor: c.borderDefault }}>
        <Text style={{ fontFamily: font.regular, fontSize: 14, lineHeight: 20, color: c.textSecondary }}>{lang}</Text>
        <Pressable onPress={() => { Clipboard.setStringAsync(text); setDone(true); }} hitSlop={6} accessibilityRole="button" accessibilityLabel={t('menu.copy')}
          style={({ pressed }) => ({ width: 32, height: 30, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}>
          <Icon name={done ? 'ok' : 'copy'} color={done ? hue('ok', c.textSecondary) : c.textSecondary} size={16} />
        </Pressable>
      </View>
      <Text selectable selectionColor={c.select} style={{ ...S.CODE, color: c.textPrimary, padding: 12 }}>{text}</Text>
    </View>
  );
}

const cellsOf = (tr: Node) => tr.children.filter((k): k is Node => typeof k !== 'string' && (k.tag === 'td' || k.tag === 'th'));

function Cell({ n, style }: { n: Node; style: TextStyle }) {
  const status = n.tag === 'td' ? wholeStatus(plainOf(n)) : null;
  return status ? <Status kind={status.kind} text={status.text} /> : <Blocks nodes={n.children} style={style} />;
}

// Кесте торлы, бас жолы сұр. Экранға сыймаса, мәтін қысылмайды: кесте солға сырғиды, жалғасы бар шеті ақшылданып тұрады.
function Table({ n }: { n: Node }) {
  const { c } = useTheme();
  const { width: screen, fontScale } = useWindowDimensions();
  const S = useTextSize();
  const [box, setBox] = useState(screen - 32);
  const [at, setAt] = useState({ left: false, right: true });
  const full = n.full ?? n;
  const { widths, tight } = useMemo(() => gridOf(nodesOf(full, ['tr']).map((tr) => cellsOf(tr).map((x) => {
    const status = x.tag === 'td' ? wholeStatus(plainOf(x)) : null;
    return status ? statusWidth(status.text, fontScale * S.z) : plainOf(x).trim();
  })), box, fontScale * S.z), [full, box, fontScale, S]);
  const rows = nodesOf(n, ['tr']).map(cellsOf).filter((r) => r.length);
  if (!rows.length) return null;
  const line = tight ? S.TABLE_TIGHT : S.TABLE_LINE;
  const total = widths.reduce((a, b) => a + b, 0);
  const wide = total > box + 1;
  const table = (
    <View style={{ width: total, borderRadius: CELL.radius, borderWidth: 1, borderColor: c.answerLine, overflow: 'hidden' }}>
      {rows.map((r, i) => {
        const head = i === 0 && r.every((x) => x.tag === 'th');
        return (
          <View key={i} style={{ flexDirection: 'row', backgroundColor: head ? c.answerHead : 'transparent', borderTopWidth: i ? 1 : 0, borderTopColor: c.answerLine }}>
            {widths.map((w, j) => (
              // Екі шеттегі бағаннан сыртқы жиектің қалыңдығы алынады.
              <View key={j} style={{ width: w - (j === 0 ? 1 : 0) - (j === widths.length - 1 ? 1 : 0), justifyContent: 'center', paddingHorizontal: tight ? CELL.tightX : CELL.x, paddingVertical: CELL.y, borderLeftWidth: j ? 1 : 0, borderLeftColor: head ? c.answerHeadLine : c.answerLine }}>
                {r[j] ? <Cell n={r[j]} style={head ? { ...line, fontFamily: font.medium } : line} /> : null}
              </View>
            ))}
          </View>
        );
      })}
    </View>
  );
  return (
    <View onLayout={(e) => { const w = e.nativeEvent.layout.width; if (Math.abs(w - box) > 1) setBox(w); }}>
      {wide ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} scrollEventThrottle={32} nestedScrollEnabled
          onScroll={(e) => {
            const { contentOffset: o, contentSize: s, layoutMeasurement: m } = e.nativeEvent;
            const left = o.x > 2, right = o.x + m.width < s.width - 2;
            if (left !== at.left || right !== at.right) setAt({ left, right });
          }}>{table}</ScrollView>
      ) : table}
      {wide && at.left ? <Fade side="left" color={c.bgBase} /> : null}
      {wide && at.right ? <Fade side="right" color={c.bgBase} /> : null}
    </View>
  );
}

function Fade({ side, color }: { side: 'left' | 'right'; color: string }) {
  const id = `fade${React.useId().replace(/\W/g, '')}`;
  return (
    <View pointerEvents="none" style={{ position: 'absolute', top: 0, bottom: 0, width: 24, ...(side === 'left' ? { left: 0 } : { right: 0 }) }}>
      <Svg width="100%" height="100%">
        <Defs>
          <LinearGradient id={id} x1={side === 'left' ? '1' : '0'} y1="0" x2={side === 'left' ? '0' : '1'} y2="0">
            <Stop offset="0" stopColor={color} stopOpacity="0" /><Stop offset="1" stopColor={color} stopOpacity="1" />
          </LinearGradient>
        </Defs>
        <Rect width="100%" height="100%" fill={`url(#${id})`} />
      </Svg>
    </View>
  );
}

function Details({ n }: { n: Node }) {
  const { c } = useTheme();
  const S = useTextSize();
  const [open, setOpen] = useState(false);
  const summary = n.children.find((k): k is Node => typeof k !== 'string' && k.tag === 'summary');
  return (
    <View style={{ borderRadius: 12, borderWidth: 1, borderColor: c.answerLine }}>
      <Pressable onPress={() => setOpen((v) => !v)} accessibilityRole="button" accessibilityState={{ expanded: open }}
        style={({ pressed }) => ({ flexDirection: 'row', gap: 8, alignItems: 'center', paddingHorizontal: CELL.x, paddingVertical: 9, opacity: dimmed(pressed) })}>
        <View style={{ flex: 1 }} pointerEvents="none"><Blocks nodes={summary?.children ?? []} style={{ ...S.TABLE_LINE, fontFamily: font.medium }} /></View>
        <View style={{ transform: [{ rotate: open ? '-90deg' : '90deg' }] }}><Icon name="chevR" color={c.textSecondary} size={16} /></View>
      </Pressable>
      {open ? <View style={{ paddingHorizontal: CELL.x, paddingBottom: 12 }}><Blocks nodes={n.children.filter((k) => k !== summary)} /></View> : null}
    </View>
  );
}
