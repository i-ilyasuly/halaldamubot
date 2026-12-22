import React, { useState } from 'react';
import { Linking, Pressable, ScrollView, Text, TextStyle, View } from 'react-native';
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

export function RichText({ html }: { html: string }) {
  return <Blocks nodes={parseHtml(html).children} />;
}

// Қатар тұрған мәтін мен ішкі тегтерді бір абзацқа жинайды.
function Blocks({ nodes, style }: { nodes: (Node | string)[]; style?: TextStyle }) {
  const { c } = useTheme();
  const out: React.ReactNode[] = [];
  let run: (Node | string)[] = [];
  const flush = () => {
    const plain = run.map((n) => (typeof n === 'string' ? n : n.tag === 'br' ? '\n' : 'x')).join('').trim();
    if (plain) out.push(<Text key={out.length} selectable style={[{ ...type.chat, color: c.textPrimary }, style]}>{trim(run).map((n, i) => <Inline key={i} n={n} />)}</Text>);
    run = [];
  };
  for (const n of nodes) {
    if (typeof n !== 'string' && BLOCK.has(n.tag)) { flush(); out.push(<Block key={out.length} n={n} style={style} />); }
    else run.push(n);
  }
  flush();
  return <View style={{ gap: 8 }}>{out}</View>;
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
      return <Text onPress={ok ? () => { Linking.openURL(url).catch(() => {}); } : undefined} style={ok ? { color: c.brandPrimary } : undefined}>{kids}</Text>;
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
      <View style={{ gap: 4 }}>
        {items.map((li, i) => (
          <View key={i} style={{ flexDirection: 'row', gap: 8 }}>
            <Text style={[{ ...type.chat, color: c.textSecondary, minWidth: 14 }, style]}>{n.tag === 'ol' ? `${i + 1}.` : '•'}</Text>
            <View style={{ flex: 1 }}><Blocks nodes={li.children} style={style} /></View>
          </View>
        ))}
      </View>
    );
  }
  if (n.tag === 'blockquote') return <View style={{ borderLeftWidth: 3, borderLeftColor: c.brandPrimary, paddingLeft: 10, paddingVertical: 2 }}><Blocks nodes={n.children} style={style} /></View>;
  if (n.tag === 'pre') return <View style={{ backgroundColor: c.bgSurface, borderRadius: 10, padding: 10 }}><Blocks nodes={n.children} style={{ fontFamily: 'monospace', fontSize: 14, lineHeight: 20 }} /></View>;
  if (n.tag === 'table') return <Table n={n} />;
  if (n.tag === 'details') return <Details n={n} />;
  return <Blocks nodes={n.children} style={style} />;
}

function Table({ n }: { n: Node }) {
  const { c } = useTheme();
  const rows = nodesOf(n, ['tr']).map((tr) => tr.children.filter((k): k is Node => typeof k !== 'string' && (k.tag === 'td' || k.tag === 'th')));
  const cols = Math.max(1, ...rows.map((r) => r.length));
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false}>
      <View style={{ borderWidth: 1, borderColor: c.borderDefault, borderRadius: 10, overflow: 'hidden' }}>
        {rows.map((r, i) => (
          <View key={i} style={{ flexDirection: 'row', borderTopWidth: i ? 1 : 0, borderTopColor: c.borderDefault, backgroundColor: r.some((x) => x.tag === 'th') ? c.bgSurface : 'transparent' }}>
            {Array.from({ length: cols }, (_, j) => (
              <View key={j} style={{ width: cols === 1 ? 300 : cols === 2 ? 156 : 130, paddingHorizontal: 8, paddingVertical: 6 }}>
                {r[j] ? <Blocks nodes={r[j].children} style={{ fontSize: 13, lineHeight: 18, ...(r[j].tag === 'th' ? { fontFamily: font.semibold } : {}) }} /> : null}
              </View>
            ))}
          </View>
        ))}
      </View>
    </ScrollView>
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
