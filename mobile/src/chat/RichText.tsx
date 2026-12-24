import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Linking, Pressable, Text, TextStyle, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { type } from '../theme/type';

// Телеграм боттың Rich HTML жауабын қосымшада көрсету (сыртқы кітапханасыз).
export type Node = { tag: string; attrs: Record<string, string>; children: (Node | string)[] };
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
const HEAD: Record<string, TextStyle> = {
  h1: { fontSize: 22, lineHeight: 28 }, h2: { fontSize: 20, lineHeight: 26 }, h3: { fontSize: 18, lineHeight: 24 },
  h4: { fontSize: 16, lineHeight: 24 }, h5: { fontSize: 16, lineHeight: 24 }, h6: { fontSize: 14, lineHeight: 20 },
};

// memo: хабарлама жіберілген сәтте ескі жауаптар қайта салынбайды, қимыл бірқалыпты өтеді.
export const RichText = React.memo(function RichText({ html }: { html: string }) {
  const tree = useMemo(() => parseHtml(html), [html]);
  return <Blocks nodes={tree.children} />;
});

// Ағынды жауап: сервер мәтінді бөлшектеп береді, ал экранда әріптеп бірқалыпты шығады.
export function StreamingText({ html, live, onDone }: { html: string; live: boolean; onDone?: () => void }) {
  const tree = useMemo(() => parseHtml(html), [html]);
  const total = useMemo(() => textLength(tree), [tree]);
  const [shown, setShown] = useState(0);
  const target = useRef(total);
  target.current = total;
  useEffect(() => {
    // Артта қалған сайын жылдамырақ, бірақ секірмейді (секундына 30 қадам).
    const timer = setInterval(() => setShown((n) => (n >= target.current ? n : Math.min(target.current, n + Math.max(2, Math.ceil((target.current - n) / 18))))), 33);
    return () => clearInterval(timer);
  }, []);
  const done = !live && shown >= total;
  useEffect(() => { if (done) onDone?.(); }, [done]); // eslint-disable-line react-hooks/exhaustive-deps
  return <Blocks nodes={cut(tree, { left: shown }).children} />;
}

const textLength = (n: Node | string): number => (typeof n === 'string' ? n.length : n.tag === 'br' || n.tag === 'hr' ? 1 : n.children.reduce<number>((s, k) => s + textLength(k), 0));

// Ағаштың алғашқы `left` таңбасын ғана қалдырады (тегтер бұзылмайды).
function cut(n: Node, budget: { left: number }): Node {
  const children: (Node | string)[] = [];
  for (const k of n.children) {
    if (budget.left <= 0) break;
    if (typeof k === 'string') { children.push(k.slice(0, budget.left)); budget.left -= k.length; }
    else if (k.tag === 'br' || k.tag === 'hr') { children.push(k); budget.left -= 1; }
    else children.push(cut(k, budget));
  }
  return { ...n, children };
}

// Бір мәтінге біріктіруге болатын блоктар: белгілеу (select) абзацтар арасынан үзілмей өтеді.
const FLOW = new Set(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol']);
const hasBox = (n: Node): boolean => n.children.some((k) => typeof k !== 'string' && (['table', 'blockquote', 'pre', 'details', 'hr'].includes(k.tag) || hasBox(k)));
const flows = (n: Node | string) => typeof n === 'string' || !BLOCK.has(n.tag) || (FLOW.has(n.tag) && !hasBox(n));

// Қатар тұрған абзацтар, тақырыптар мен тізімдер бір Text болады; кесте, дәйексөз, жиналмалы блок бөлек.
function Blocks({ nodes, style }: { nodes: (Node | string)[]; style?: TextStyle }) {
  const { c } = useTheme();
  const out: React.ReactNode[] = [];
  let parts: React.ReactNode[] = [];
  let run: (Node | string)[] = [];
  // Абзац арасы — жарты жол; тақырыптан кейін бос жол қойылмайды.
  let afterHead = false;
  const add = (node: React.ReactNode, head = false) => {
    if (parts.length) {
      parts.push('\n');
      if (!afterHead) parts.push(<Text key={`g${parts.length}`} style={{ fontSize: 6, lineHeight: head ? 16 : 10 }}>{'\n'}</Text>);
    }
    parts.push(node);
    afterHead = head;
  };
  const flushRun = () => {
    const plain = run.map((n) => (typeof n === 'string' ? n : n.tag === 'br' ? '\n' : 'x')).join('').trim();
    if (plain) add(<Text key={`r${parts.length}`}>{trim(run).map((n, i) => <Inline key={i} n={n} />)}</Text>);
    run = [];
  };
  const flush = () => {
    flushRun();
    if (parts.length) out.push(<Text key={out.length} selectable selectionColor={c.borderStrong} style={[{ ...type.chat, color: c.textPrimary }, style]}>{parts}</Text>);
    parts = [];
  };
  for (const n of nodes) {
    if (!flows(n)) { flush(); out.push(<Block key={out.length} n={n as Node} style={style} />); continue; }
    if (typeof n === 'string' || !BLOCK.has(n.tag)) { run.push(n); continue; }
    flushRun();
    if (n.tag === 'ul' || n.tag === 'ol') add(<Text key={`l${parts.length}`}>{listText(n, 0)}</Text>);
    else if (n.tag === 'p') add(<Text key={`p${parts.length}`}>{trim(n.children).map((k, i) => <Inline key={i} n={k} />)}</Text>);
    else add(<Text key={`h${parts.length}`} style={{ ...HEAD[n.tag], fontFamily: font.semibold }}>{trim(n.children).map((k, i) => <Inline key={i} n={k} />)}</Text>, true);
  }
  flush();
  return <View style={{ gap: 10 }}>{out}</View>;
}

function listText(list: Node, depth: number): React.ReactNode[] {
  const items = list.children.filter((k): k is Node => typeof k !== 'string' && k.tag === 'li');
  return items.map((li, i) => {
    const inner = li.children.filter((k) => typeof k === 'string' || (k.tag !== 'ul' && k.tag !== 'ol'));
    const nested = li.children.filter((k): k is Node => typeof k !== 'string' && (k.tag === 'ul' || k.tag === 'ol'));
    return (
      <Text key={i}>
        {i ? '\n' : ''}{'   '.repeat(depth)}{list.tag === 'ol' ? `${i + 1}.  ` : '•  '}
        {trim(inner).map((k, j) => (typeof k !== 'string' && k.tag === 'p' ? <Text key={j}>{k.children.map((x, q) => <Inline key={q} n={x} />)}</Text> : <Inline key={j} n={k} />))}
        {nested.map((k, j) => <Text key={`n${j}`}>{'\n'}{listText(k, depth + 1)}</Text>)}
      </Text>
    );
  });
}

function trim(run: (Node | string)[]) {
  const r = [...run];
  if (typeof r[0] === 'string') r[0] = r[0].replace(/^\s+/, '');
  const l = r.length - 1;
  if (l >= 0 && typeof r[l] === 'string') r[l] = (r[l] as string).replace(/\s+$/, '');
  return r;
}

function Inline({ n }: { n: Node | string }) {
  const { c } = useTheme();
  if (typeof n === 'string') return <>{n}</>;
  if (n.tag === 'br') return <>{'\n'}</>;
  const kids = n.children.map((k, i) => <Inline key={i} n={k} />);
  switch (n.tag) {
    case 'b': case 'strong': return <Text style={{ fontFamily: font.semibold }}>{kids}</Text>;
    case 'i': case 'em': case 'cite': return <Text style={{ fontStyle: 'italic' }}>{kids}</Text>;
    case 'u': return <Text style={{ textDecorationLine: 'underline' }}>{kids}</Text>;
    case 's': case 'del': return <Text style={{ textDecorationLine: 'line-through' }}>{kids}</Text>;
    case 'code': return <Text style={{ fontFamily: 'monospace', backgroundColor: c.bgSurface2 }}>{kids}</Text>;
    case 'a': {
      const url = n.attrs.href ?? '';
      const ok = /^(https?:|tel:|tg:)/i.test(url);
      return <Text onPress={ok ? () => { Linking.openURL(url).catch(() => {}); } : undefined} style={ok ? { textDecorationLine: 'underline' } : undefined}>{kids}</Text>;
    }
    default: return <>{kids}</>;
  }
}

const nodesOf = (n: Node, tags: string[]): Node[] => n.children.flatMap((k) => (typeof k === 'string' ? [] : tags.includes(k.tag) ? [k] : nodesOf(k, tags)));

function Block({ n, style }: { n: Node; style?: TextStyle }) {
  const { c } = useTheme();
  if (n.tag === 'hr') return <View style={{ height: 1, backgroundColor: c.borderDefault, marginVertical: 2 }} />;
  if (n.tag in HEAD) return <Blocks nodes={n.children} style={{ ...HEAD[n.tag], fontFamily: font.semibold }} />;
  if (n.tag === 'ul' || n.tag === 'ol') {
    const items = n.children.filter((k): k is Node => typeof k !== 'string' && k.tag === 'li');
    return (
      <View style={{ gap: 6 }}>
        {items.map((li, i) => (
          <View key={i} style={{ flexDirection: 'row', gap: 8 }}>
            <Text style={[{ ...type.chat, color: c.textSecondary, minWidth: 14 }, style]}>{n.tag === 'ol' ? `${i + 1}.` : '•'}</Text>
            <View style={{ flex: 1 }}><Blocks nodes={li.children} style={style} /></View>
          </View>
        ))}
      </View>
    );
  }
  if (n.tag === 'blockquote') return <View style={{ borderLeftWidth: 3, borderLeftColor: c.borderStrong, paddingLeft: 12, paddingVertical: 2 }}><Blocks nodes={n.children} style={style} /></View>;
  if (n.tag === 'pre') return <View style={{ backgroundColor: c.bgSurface, borderRadius: 10, padding: 10 }}><Blocks nodes={n.children} style={{ fontFamily: 'monospace', fontSize: 14, lineHeight: 20 }} /></View>;
  if (n.tag === 'table') return <Table n={n} />;
  if (n.tag === 'details') return <Details n={n} />;
  return <Blocks nodes={n.children} style={style} />;
}

// Телефон экранына кесте: 2 баған — толық енге; 3 және одан көп баған — әр жол бөлек карточка (көлденең айналдырусыз).
function Table({ n }: { n: Node }) {
  const { c } = useTheme();
  const rows = nodesOf(n, ['tr']).map((tr) => tr.children.filter((k): k is Node => typeof k !== 'string' && (k.tag === 'td' || k.tag === 'th')));
  if (!rows.length) return null;
  const cols = Math.max(1, ...rows.map((r) => r.length));
  const head = rows.length > 1 && rows[0].every((x) => x.tag === 'th') ? rows[0] : null;
  const body = head ? rows.slice(1) : rows;
  const cellStyle: TextStyle = { fontSize: 14, lineHeight: 20 };
  const cell = (x: Node | undefined, style?: TextStyle) => (x ? <Blocks nodes={x.children} style={{ ...cellStyle, ...style }} /> : null);
  const box = { borderWidth: 1, borderColor: c.borderDefault, borderRadius: 14, overflow: 'hidden' as const };

  if (cols >= 3) {
    return (
      <View style={{ gap: 8 }}>
        {body.map((r, i) => (
          <View key={i} style={[box, { backgroundColor: c.bgSurface, padding: 12, gap: 6 }]}>
            {cell(r[0], { fontFamily: font.semibold, fontSize: 15 })}
            {r.slice(1).map((x, j) => (
              <View key={j} style={{ flexDirection: 'row', gap: 10 }}>
                {head ? <View style={{ flex: 2 }}>{cell(head[j + 1], { color: c.textSecondary })}</View> : null}
                <View style={{ flex: 3 }}>{cell(x)}</View>
              </View>
            ))}
          </View>
        ))}
      </View>
    );
  }
  return (
    <View style={box}>
      {rows.map((r, i) => {
        const isHead = !!head && i === 0;
        return (
          <View key={i} style={{ flexDirection: 'row', borderTopWidth: i ? 1 : 0, borderTopColor: c.borderDefault, backgroundColor: isHead ? c.bgSurface2 : i % 2 ? c.bgSurface : 'transparent' }}>
            {Array.from({ length: cols }, (_, j) => (
              <View key={j} style={{ flex: cols === 2 && j === 1 ? 3 : 2, paddingHorizontal: 12, paddingVertical: 9 }}>
                {cell(r[j], isHead ? { fontFamily: font.semibold } : j === 0 && cols === 2 ? { color: c.textSecondary } : undefined)}
              </View>
            ))}
          </View>
        );
      })}
    </View>
  );
}

function Details({ n }: { n: Node }) {
  const { c } = useTheme();
  const [open, setOpen] = useState(false);
  const summary = n.children.find((k): k is Node => typeof k !== 'string' && k.tag === 'summary');
  return (
    <View style={{ borderRadius: 12, backgroundColor: c.bgSurface, padding: 10, gap: 8 }}>
      <Pressable onPress={() => setOpen((v) => !v)} accessibilityRole="button" style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
        <Text style={{ ...type.chatStrong, color: c.textSecondary }}>{open ? '▾' : '▸'}</Text>
        <View style={{ flex: 1 }}><Blocks nodes={summary?.children ?? []} style={{ fontFamily: font.semibold }} /></View>
      </Pressable>
      {open ? <Blocks nodes={n.children.filter((k) => k !== summary)} /> : null}
    </View>
  );
}
