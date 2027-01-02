import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { Image, Linking, Pressable, ScrollView, Text, TextStyle, useWindowDimensions, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import type { AgentItem, ApiProduct } from '../api/client';
import { Glyph } from '../components/Glyph';
import { Icon } from '../components/Icon';
import { Status } from '../components/Status';
import { t } from '../i18n';
import { cleanBrandTitle } from '../places/detail/model';
import { rowAddress } from '../places/address';
import { haptic, tap } from '../places/haptics';
import { ListCard } from '../places/ListCard';
import { fmtDist } from '../places/mapPlaces';
import { toCardModel } from '../components/cardModel';
import { ProductList } from '../products/ProductList';
import { dimmed } from '../theme/motion';
import { useHue } from '../theme/hue';
import { STATUS } from '../theme/status';
import { TINTS } from '../theme/tiles';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { ANY_MARK, kindAfter, LEADING_RICH, LEADING_STATUS, MARK_CHAR, RICH_ICON_MAP, RichIconMeta, SOURCE_MARK, STATUS_ICON_MAP, statusLead, wholeStatus } from './marks';
import { CELL, gapBetween, gridOf, HEAD, LIST, statusWidth } from './answerStyle';
import { useSelectable } from './DoubleTapLike';
import { useTextSize } from './textSize';

export type RichChatCtx = {
  products?: ApiProduct[];
  alternatives?: ApiProduct[];
  items?: AgentItem[];
  onPhoto?: (uri: string) => void;
  onOpenOrg?: (orgKey: string, orgTitle: string, city?: string) => void;
  onPickItem?: (it: AgentItem) => void;
  onPickInlineOrg?: (it: Extract<AgentItem, { kind: 'company' }>) => void;
  onSelectProduct?: (p: ApiProduct) => void;
};
export const RichChatContext = createContext<RichChatCtx>({});

export function extractInlineCardIds(html?: string): Set<string> {
  const ids = new Set<string>();
  if (!html || !/<cards\b/i.test(html)) return ids;
  for (const m of html.matchAll(/<cards\b[^>]*?\bids\s*=\s*"([^"]+)"[^>]*?\/?>/gi)) {
    for (const raw of m[1].split(',')) {
      const id = raw.trim();
      if (id) ids.add(id);
    }
  }
  return ids;
}

const normOrgTitle = (s: string) =>
  (cleanBrandTitle(s) || s)
    .toLowerCase()
    .replace(/[«»"'`’.,:;!?()[\]{}📍🍽️🍔🍰☕🏪🏭🛒🥩🍗🐟🍞]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();

function matchCompanyItem(idOrTitle: string, items?: AgentItem[]): Extract<AgentItem, { kind: 'company' }> | undefined {
  if (!idOrTitle || !items?.length) return undefined;
  const companies = items.filter((it): it is Extract<AgentItem, { kind: 'company' }> => it.kind === 'company');
  if (!companies.length) return undefined;
  const raw = idOrTitle.trim();
  const byId = companies.find((c) => c.id === raw);
  if (byId) return byId;
  const key = normOrgTitle(raw);
  if (!key || key.length < 2) return undefined;
  return companies.find((c) => {
    const ck = normOrgTitle(c.title);
    return ck === key || (ck.length >= 3 && (key.includes(ck) || ck.includes(key)));
  });
}

/** Берілген мекемеге тиесілі өнімдерді дәл `org_key` не таза бренд атауы арқылы іріктейді. */
function productsForOrg(it: Extract<AgentItem, { kind: 'company' }>, products?: ApiProduct[]): ApiProduct[] {
  if (!products?.length) return [];
  const ok = (it.org_key ?? '').trim().toLowerCase();
  const itKey = normOrgTitle(it.title);
  return products.filter((p) => {
    if (ok && p.org && p.org.trim().toLowerCase() === ok) return true;
    const pk = normOrgTitle(p.org_title || p.org || '');
    return !!pk && !!itKey && (pk === itKey || (pk.length >= 3 && itKey.length >= 3 && (pk.includes(itKey) || itKey.includes(pk))));
  });
}

/** Мәтін ішінде <org-card id="..."/> немесе авто-инлайн <h3> арқылы көрсетілген мекеме id-лерін қайтарады (төменде қайталанбауы үшін). */
export function extractInlineOrgIds(html?: string, items?: AgentItem[]): Set<string> {
  const ids = new Set<string>();
  if (!html) return ids;
  if (/<org-card\b/i.test(html)) {
    for (const m of html.matchAll(/<org-card\b[^>]*?\bid\s*=\s*"([^"]+)"[^>]*?\/?>/gi)) {
      const matched = matchCompanyItem(m[1], items);
      if (matched) ids.add(matched.id);
      else if (m[1].trim()) ids.add(m[1].trim());
    }
    return ids;
  }
  const companies = (items ?? []).filter((it): it is Extract<AgentItem, { kind: 'company' }> => it.kind === 'company');
  if (companies.length < 2 || !/<h[2-4]\b/i.test(html)) return ids;
  const tree = parseHtml(html);
  for (const node of tree.children) {
    if (typeof node === 'string' || !/^h[2-4]$/.test(node.tag)) continue;
    const matched = matchCompanyItem(plainOf(node), companies);
    if (matched) ids.add(matched.id);
  }
  return ids.size >= 2 ? ids : new Set<string>();
}

/** Ақылды гибрид: мәтін ішіндегі әр <org-card> орнына сол мекеменің өз өнім каруселі қойылатын болса, сол өнім id-лерін қайтарады (жауап басында қайталанбауы үшін). */
export function extractOrgInlineProductIds(html?: string, items?: AgentItem[], products?: ApiProduct[]): Set<string> {
  const out = new Set<string>();
  if (!html || !items?.length || !products?.length) return out;
  const orgIds = extractInlineOrgIds(html, items);
  if (orgIds.size < 2) return out;
  for (const it of items) {
    if (it.kind !== 'company' || !orgIds.has(it.id)) continue;
    for (const p of productsForOrg(it, products)) {
      if (p.id) out.add(p.id);
    }
  }
  return out;
}

/** Егер ЖИ 2+ мекемені <h3> бөлімдерімен жазып, бірақ <org-card> тегін ұмытса — Ә нұсқасымен (тақырып + сипаттама → астында карточка) өзі қояды. */
function injectAutoInlineOrgs(tree: Node, items?: AgentItem[]): Node {
  const companies = (items ?? []).filter((it): it is Extract<AgentItem, { kind: 'company' }> => it.kind === 'company');
  if (companies.length < 2) return tree;
  const hasExplicit = tree.children.some((k) => typeof k !== 'string' && k.tag === 'org-card');
  if (hasExplicit) return tree;
  const headingMatches = new Map<number, string>();
  const used = new Set<string>();
  tree.children.forEach((k, idx) => {
    if (typeof k === 'string' || !/^h[2-4]$/.test(k.tag)) return;
    const m = matchCompanyItem(plainOf(k), companies);
    if (m && !used.has(m.id)) {
      used.add(m.id);
      headingMatches.set(idx, m.id);
    }
  });
  if (headingMatches.size < 2) return tree;
  const out: (Node | string)[] = [];
  let pendingOrgId: string | null = null;
  for (let i = 0; i < tree.children.length; i++) {
    const k = tree.children[i];
    const nextMatch = headingMatches.get(i);
    if (nextMatch) {
      if (pendingOrgId) {
        out.push({ tag: 'org-card', attrs: { id: pendingOrgId }, children: [] });
      }
      pendingOrgId = nextMatch;
      out.push(k);
      continue;
    }
    if (pendingOrgId && typeof k !== 'string' && (k.tag === 'hr' || k.tag === 'blockquote' || /^h[1-6]$/.test(k.tag))) {
      out.push({ tag: 'org-card', attrs: { id: pendingOrgId }, children: [] });
      pendingOrgId = null;
    }
    out.push(k);
  }
  if (pendingOrgId) {
    out.push({ tag: 'org-card', attrs: { id: pendingOrgId }, children: [] });
  }
  return { ...tree, children: out };
}

// Телеграм боттың Rich HTML жауабын қосымшада көрсету (сыртқы кітапханасыз).
export type Node = { tag: string; attrs: Record<string, string>; children: (Node | string)[]; full?: Node };
const VOID = new Set(['br', 'hr', 'img', 'cards', 'org-card']);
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

const BLOCK = new Set(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'blockquote', 'pre', 'table', 'details', 'hr', 'div', 'cards', 'org-card']);
// memo: хабарлама жіберілген сәтте ескі жауаптар қайта салынбайды, қимыл бірқалыпты өтеді.
export const RichText = React.memo(function RichText({ html }: { html: string }) {
  const ctx = useContext(RichChatContext);
  const tree = useMemo(() => injectAutoInlineOrgs(parseHtml(html), ctx.items), [html, ctx.items]);
  return <Blocks nodes={tree.children} root />;
});

// Ағынды жауап: сервер мәтінді бөлшектеп береді, ал экранда әріптеп бірқалыпты шығады.
export function StreamingText({ html, live, onDone }: { html: string; live: boolean; onDone?: () => void }) {
  const ctx = useContext(RichChatContext);
  const tree = useMemo(() => injectAutoInlineOrgs(parseHtml(html), ctx.items), [html, ctx.items]);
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
        haptic.streamTick();
        return Math.min(target.current, n + Math.max(4, Math.ceil((target.current - n) / 6)));
      });
    }, 33);
    return () => clearInterval(timer);
  }, [done]);
  useEffect(() => { if (done) onDone?.(); }, [done]); // eslint-disable-line react-hooks/exhaustive-deps
  return <Blocks nodes={cut(tree, { left: shown }).children} root />;
}

const textLength = (n: Node | string): number => (typeof n === 'string' ? n.length : n.tag === 'br' || n.tag === 'hr' || n.tag === 'cards' || n.tag === 'org-card' ? 1 : n.children.reduce<number>((s, k) => s + textLength(k), 0));

// Ағаштың алғашқы `left` таңбасын ғана қалдырады (тегтер мен UTF-16 смайлик жұптары бұзылмайды).
function cut(n: Node, budget: { left: number }): Node {
  const children: (Node | string)[] = [];
  for (const k of n.children) {
    if (budget.left <= 0) break;
    if (typeof k === 'string') {
      let take = Math.min(k.length, budget.left);
      if (take > 0 && take < k.length) {
        const last = k.charCodeAt(take - 1);
        if (last >= 0xD800 && last <= 0xDBFF) take += 1;
      }
      children.push(k.slice(0, take));
      budget.left -= take;
    }
    else if (k.tag === 'br' || k.tag === 'hr' || k.tag === 'cards' || k.tag === 'org-card') { children.push(k); budget.left -= 1; }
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

// Тақырып, тізім тармағы немесе дәйексөз басындағы мағыналық смайликті бөліп алады (нақты 2 қабатты Iconsax Bulk SVG салу үшін).
const LEAD_WRAP = new Set(['b', 'strong', 'i', 'em', 'span', 'u']);
function extractLeadingRich(nodes: (Node | string)[], descendP = false): { meta: RichIconMeta; rest: (Node | string)[] } | null {
  for (let i = 0; i < nodes.length; i++) {
    const k = nodes[i];
    if (typeof k === 'string') {
      if (!k.trim()) continue;
      const mRich = LEADING_RICH.exec(k);
      const mStat = !mRich && descendP ? LEADING_STATUS.exec(k) : null;
      const m = mRich ?? mStat;
      if (!m) return null;
      const meta = mRich ? RICH_ICON_MAP[m[1]] : STATUS_ICON_MAP[m[1]];
      if (!meta) return null;
      const tail = k.slice(m[0].length);
      const rest = [...nodes.slice(0, i), ...(tail ? [tail] : []), ...nodes.slice(i + 1)];
      return { meta, rest };
    }
    if (LEAD_WRAP.has(k.tag) || (descendP && k.tag === 'p')) {
      const inner = extractLeadingRich(k.children, descendP && k.tag !== 'p');
      if (!inner) return null;
      const hasContent = inner.rest.some((x) => (typeof x === 'string' ? x.length > 0 : true));
      const rest = [...nodes.slice(0, i), ...(hasContent ? [{ ...k, children: inner.rest }] : []), ...nodes.slice(i + 1)];
      return { meta: inner.meta, rest };
    }
    return null;
  }
  return null;
}

// Қатар тұрған абзацтар мен тақырыптар бір Text болады: белгілеу (select) арасынан үзілмей өтеді.
const FLOW = new Set(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']);
const SAFE_URL = /^(https?:|tel:|tg:)/i;
const hasBox = (n: Node): boolean => n.children.some((k) => typeof k !== 'string' && ((BLOCK.has(k.tag) && k.tag !== 'p') || hasBox(k)));
const hasSafeLink = (n: Node): boolean => n.children.some((k) => typeof k !== 'string' && ((k.tag === 'a' && SAFE_URL.test(k.attrs.href ?? '')) || hasSafeLink(k)));
const isSourceChips = (n: Node) => n.tag === 'p' && isSource(n) && hasSafeLink(n);
const isRichHead = (n: Node) => n.tag in HEAD && !!extractLeadingRich(n.children, false);
const isOrgHead = (n: Node, items?: AgentItem[]) => (n.tag === 'h2' || n.tag === 'h3' || n.tag === 'h4') && !!matchCompanyItem(plainOf(n), items);
const flows = (n: Node | string, items?: AgentItem[]) => typeof n === 'string' || !BLOCK.has(n.tag) || (FLOW.has(n.tag) && !hasBox(n) && !isSourceChips(n) && !isRichHead(n) && !isOrgHead(n, items));
const FULL_BLEED = new Set(['table', 'details', 'cards', 'org-card']);

/** Блоктардың арасы answerStyle.ts кестесінен алынады. root — жауаптың өзі (кесте, callout, аккордеон карточкамен бір шетте). */
function Blocks({ nodes, style, root }: { nodes: (Node | string)[]; style?: TextStyle; root?: boolean }) {
  const { c } = useTheme();
  const S = useTextSize();
  const selectable = useSelectable();
  const chatCtx = useContext(RichChatContext);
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
    if (parts.length) out.push(<Text key={out.length} selectable={selectable} selectionColor={c.select} style={[S.LINE, { color: c.textPrimary, marginTop: top }, style]}>{parts}</Text>);
    parts = [];
  };
  for (const n of nodes) {
    if (!flows(n, chatCtx.items)) {
      flush();
      const block = n as Node;
      const chips = isSourceChips(block);
      out.push(
        <View key={out.length} style={{ marginTop: before ? (chips ? 12 : gapBetween(before, block)) : 0, marginHorizontal: root && FULL_BLEED.has(block.tag) ? -8 : 0 }}>
          {chips ? <SourceChips n={block} /> : <Block n={block} style={style} />}
        </View>,
      );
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
/** «Дереккөз: …» жолы: сілтемесі бар болса, басылатын капсула-чипке айналады; мәтін болса, кіші анықтама. */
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

function SourceChips({ n }: { n: Node }) {
  const { c } = useTheme();
  const S = useTextSize();
  const links = nodesOf(n, ['a']).filter((a) => SAFE_URL.test(a.attrs.href ?? ''));
  if (!links.length) return null;
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {links.map((a, i) => {
        const url = a.attrs.href ?? '';
        const text = plainOf(a).replace(/\s*\((?:https?:\/\/)?[\w-]+(?:\.[\w-]+)+\/?\)/g, '').trim() || url;
        const external = /^https?:/i.test(url);
        return (
          <Pressable
            key={`${url}-${i}`}
            onPress={() => { Linking.openURL(url).catch(() => {}); }}
            accessibilityRole="link"
            accessibilityLabel={text}
            style={({ pressed }) => ({
              flexDirection: 'row', alignItems: 'center', gap: 6,
              minHeight: 34, maxWidth: '100%', paddingHorizontal: 12, paddingVertical: 6,
              borderRadius: 999, backgroundColor: pressed ? c.bgSurface2 : c.bgSurface,
              borderWidth: 1, borderColor: c.borderDefault,
            })}
          >
            <Glyph name="telescope" color={c.blue} size={14} />
            <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: Math.round(13 * S.z), lineHeight: Math.round(18 * S.z), color: c.link, flexShrink: 1 }}>{text}</Text>
            {external ? <Text style={{ fontFamily: font.medium, fontSize: Math.round(12 * S.z), color: c.textTertiary }}>↗</Text> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

function trim(run: (Node | string)[]) {
  const r = [...run];
  if (typeof r[0] === 'string') r[0] = r[0].replace(/^\s+/, '');
  const l = r.length - 1;
  if (l >= 0 && typeof r[l] === 'string') r[l] = (r[l] as string).replace(/\s+$/, '');
  return r;
}

/** Сөйлем ішіндегі ✅ ⚠ ❌ және мағыналық иконкалар — Iconsax белгісі + Halal Sage & Emerald түсімен. */
function Marks({ s }: { s: string }) {
  const { scheme } = useTheme();
  const parts = s.split(ANY_MARK); // [мәтін, белгі, мәтін, белгі, …]
  if (parts.length === 1) return <>{s}</>;
  const nodes: React.ReactNode[] = [];
  if (parts[0]) nodes.push(parts[0]);
  for (let i = 1; i < parts.length; i += 2) {
    const sign = parts[i];
    const after = parts[i + 1] ?? '';
    const rich = RICH_ICON_MAP[sign];
    if (rich) {
      const gap = after && !/^[,.;:!?)\]]/.test(after) ? '\u00a0' : null;
      nodes.push(
        <React.Fragment key={i}>
          <Text style={{ fontFamily: 'MarksRich', color: TINTS[scheme][rich.tint] }}>{sign}</Text>
          {gap}
        </React.Fragment>,
      );
      if (after) nodes.push(after);
      continue;
    }
    const kind = kindAfter(sign, after);
    const [family, char] = MARK_CHAR[kind];
    const lead = statusLead(after);
    nodes.push(
      <React.Fragment key={i}>
        <Text style={{ fontFamily: family, color: STATUS[scheme][kind].icon }}>{char}</Text>
        {'\u00a0'}
        {lead ? <Text style={{ fontFamily: font.semibold, color: STATUS[scheme][kind].fg }}>{after.slice(0, lead.len)}</Text> : null}
      </React.Fragment>,
    );
    const tail = lead ? after.slice(lead.len) : after;
    if (tail) nodes.push(tail);
  }
  return <>{nodes}</>;
}

const normEntityKey = (s: string) =>
  s.toLowerCase().replace(/[«»"'`.,!?;:()]/g, ' ').replace(/\s+/g, ' ').trim();

function itemRegion(it?: AgentItem): string {
  return it && it.kind === 'company' ? (it.region || '') : '';
}

function resolveEntityTarget(rawLabel: string, ctx: RichChatCtx): (() => void) | undefined {
  const key = normEntityKey(rawLabel);
  if (!key || key.length < 2 || key.length > 60) return undefined;
  const allProds = [...(ctx.products ?? []), ...(ctx.alternatives ?? [])];
  if (ctx.onSelectProduct && allProds.length) {
    const exactProd = allProds.find((p) => normEntityKey(p.name) === key || normEntityKey(`${p.name} ${p.weight || ''}`) === key);
    if (exactProd) return () => { tap(8); ctx.onSelectProduct!(exactProd); };
  }
  if (ctx.onOpenOrg) {
    const firstItemCity = itemRegion((ctx.items ?? []).find((it) => !!itemRegion(it)));
    for (const p of allProds) {
      if (!p.org) continue;
      const cleanOrg = cleanBrandTitle(p.org_title) || p.org_title;
      if (normEntityKey(cleanOrg) === key || normEntityKey(p.org_title) === key || normEntityKey(p.org.replace(/-/g, ' ')) === key) {
        const matchIt = (ctx.items ?? []).find((it) => it.kind === 'company' && (normEntityKey(cleanBrandTitle(it.title) || it.title) === key || normEntityKey(it.title) === key));
        return () => { tap(8); ctx.onOpenOrg!(p.org, cleanOrg, itemRegion(matchIt) || firstItemCity || undefined); };
      }
    }
    for (const it of ctx.items ?? []) {
      if (it.kind !== 'company' || !it.id) continue;
      const cleanIt = cleanBrandTitle(it.title) || it.title;
      if (normEntityKey(cleanIt) === key || normEntityKey(it.title) === key) {
        return () => { tap(8); ctx.onOpenOrg!(it.id, cleanIt, it.region || undefined); };
      }
    }
  }
  return undefined;
}

function Inline({ n }: { n: Node | string }) {
  const { c, scheme } = useTheme();
  const S = useTextSize();
  const chatCtx = useContext(RichChatContext);
  if (typeof n === 'string') return <Marks s={n} />;
  if (n.tag === 'br') return <>{'\n'}</>;
  const kids = n.children.map((k, i) => <Inline key={i} n={k} />);
  switch (n.tag) {
    case 'org': {
      const oid = (n.attrs.id ?? '').trim();
      const label = plainOf(n).trim() || oid;
      const canOpen = !!oid && !!chatCtx.onOpenOrg;
      const matchIt = (chatCtx.items ?? []).find((it) => it.kind === 'company' && (it.id === oid || normEntityKey(cleanBrandTitle(it.title) || it.title) === normEntityKey(label)));
      const ctxCity = itemRegion(matchIt) || itemRegion((chatCtx.items ?? []).find((it) => !!itemRegion(it))) || undefined;
      return (
        <Text
          onPress={canOpen ? () => { tap(8); chatCtx.onOpenOrg!(oid, label, ctxCity); } : undefined}
          style={{ fontFamily: font.semibold, color: canOpen ? c.brandLink : c.textPrimary }}
        >
          {kids}
        </Text>
      );
    }
    case 'b': case 'strong': {
      const onTap = resolveEntityTarget(plainOf(n), chatCtx);
      if (onTap) {
        return (
          <Text
            onPress={onTap}
            style={{ fontFamily: font.semibold, color: c.brandLink }}
          >
            {kids}
          </Text>
        );
      }
      return <Text style={{ fontFamily: font.semibold }}>{kids}</Text>;
    }
    case 'i': case 'em': case 'cite': return <Text style={{ fontStyle: 'italic' }}>{kids}</Text>;
    case 'u': return <Text style={{ textDecorationLine: 'underline' }}>{kids}</Text>;
    case 's': case 'del': return <Text style={{ textDecorationLine: 'line-through' }}>{kids}</Text>;
    case 'code': return <Text style={{ fontFamily: 'monospace', fontSize: S.CODE.fontSize, color: c.codeText, backgroundColor: c.bgSurface2 }}><Text style={{ fontSize: 6 }}>{'\u00a0'}</Text>{kids}<Text style={{ fontSize: 6 }}>{'\u00a0'}</Text></Text>;
    case 'a': {
      const url = n.attrs.href ?? '';
      const ok = SAFE_URL.test(url);
      return <Text onPress={ok ? () => { Linking.openURL(url).catch(() => {}); } : undefined} style={ok ? { color: c.link, fontFamily: font.medium } : undefined}>{kids}{ok && /^https?:/i.test(url) ? '\u00a0↗' : ''}</Text>;
    }
    default: return <>{kids}</>;
  }
}

const nodesOf = (n: Node, tags: string[]): Node[] => n.children.flatMap((k) => (typeof k === 'string' ? [] : tags.includes(k.tag) ? [k] : nodesOf(k, tags)));

// Дәйексөздің мағынасына қарай өте жеңіл ашық тік сызық (ауыр фонсыз, Chrome/Antigravity стилінде).
const CONDITIONAL_BQ = /(рұқсат|халал|разрешен|халяль).{0,90}(тыйым|харам|запрещ)|(тыйым|харам|запрещ).{0,90}(рұқсат|халал|разрешен|халяль)|екі түрі|байланысты|зависит от/i;
const HARD_DANGER_BQ = /❌|қара тізім|ч[её]рн\w* спис|тоқтатылған|отозван|доңыз|шошқа|свин/i;
const DANGER_BQ = /харам|тыйым|запрещ/i;
const WARN_BQ = /⚠|күмәнді|күдікті|ескерту|назар аудар|сомнительн|внимание|осторожн|мерзімі өткен|просрочен/i;
const HALAL_BQ = /✅|рұқсат етіл|белсенді|халал|разрешен|халяль|пәтуа|фетв|fatua/i;

function quoteTone(txt: string): 'danger' | 'warn' | 'halal' | 'neutral' {
  if (HARD_DANGER_BQ.test(txt)) return 'danger';
  if (CONDITIONAL_BQ.test(txt) || WARN_BQ.test(txt)) return 'warn';
  if (DANGER_BQ.test(txt)) return 'danger';
  if (HALAL_BQ.test(txt)) return 'halal';
  return 'neutral';
}

function Callout({ n, style }: { n: Node; style?: TextStyle }) {
  const { c, scheme } = useTheme();
  const S = useTextSize();
  const tone = quoteTone(plainOf(n));
  const barColor = tone === 'danger' ? c.quoteHaramBar : tone === 'warn' ? c.quoteWarnBar : tone === 'halal' ? c.quoteHalalBar : c.quoteNeutralBar;
  const lead = extractLeadingRich(n.children, true);
  const iconSize = Math.round(18 * S.z);
  const lh = (style?.lineHeight ?? S.LINE.lineHeight ?? 24) as number;
  return (
    <View style={{ paddingLeft: 14, paddingVertical: 2, marginLeft: 2 }}>
      <View style={{ position: 'absolute', left: 0, top: 3, bottom: 3, width: 3, borderRadius: 2, backgroundColor: barColor }} />
      {lead ? (
        <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8 }}>
          <View style={{ marginTop: Math.max(0, Math.round((lh - iconSize) / 2)) }}>
            <Glyph name={lead.meta.glyph} color={TINTS[scheme][lead.meta.tint]} size={iconSize} />
          </View>
          <View style={{ flex: 1 }}>
            <Blocks nodes={lead.rest} style={style} />
          </View>
        </View>
      ) : (
        <Blocks nodes={n.children} style={style} />
      )}
    </View>
  );
}

function InlineCardsBlock({ n }: { n: Node }) {
  const ctx = useContext(RichChatContext);
  const rawIds = (n.attrs.ids ?? '').split(',').map((x) => x.trim()).filter(Boolean);
  if (!rawIds.length || !ctx.products?.length) return null;
  const byId = new Map(ctx.products.map((p) => [p.id, p]));
  const matched = rawIds.map((id) => byId.get(id)).filter((p): p is ApiProduct => !!p);
  if (!matched.length) return null;
  return (
    <ProductList
      items={matched}
      onPhoto={ctx.onPhoto ?? (() => {})}
      onOpenOrg={ctx.onOpenOrg}
      onSelectProduct={ctx.onSelectProduct}
    />
  );
}

function InlineBrandHeading({ it, headStyle }: { it: Extract<AgentItem, { kind: 'company' }>; headStyle: TextStyle }) {
  const { c, scheme } = useTheme();
  const ctx = useContext(RichChatContext);
  const [imgErr, setImgErr] = useState(false);
  const title = cleanBrandTitle(it.title) || it.title;
  const kind = toCardModel(it).kind ?? 'none';
  const hasLogo = !!it.image_url && !imgErr;
  const statusLabel = kind === 'active'
    ? t('status.active')
    : kind === 'soon'
      ? t('status.soon')
      : kind === 'expired'
        ? t('status.expired')
        : kind === 'stopped'
          ? t('status.stopped')
          : '';
  const metaParts = [
    statusLabel,
    it.date_end && kind !== 'stopped' ? t('place.until', { d: it.date_end }) : '',
    it.distance_m !== undefined ? fmtDist(it.distance_m, it.approx) : '',
  ].filter(Boolean);
  const canOpen = !!ctx.onOpenOrg;
  return (
    <Pressable
      disabled={!canOpen}
      onPress={() => {
        if (!canOpen) return;
        tap(8);
        ctx.onOpenOrg!(it.id, title, it.region || undefined);
      }}
      accessibilityRole={canOpen ? 'button' : undefined}
      accessibilityLabel={title}
      style={({ pressed }) => ({
        flexDirection: 'row',
        alignItems: 'center',
        gap: 10,
        opacity: canOpen ? dimmed(pressed) : 1,
      })}
    >
      <View
        style={{
          width: 30,
          height: 30,
          borderRadius: 9,
          overflow: 'hidden',
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: hasLogo ? '#ffffff' : c.bgSurface2,
          borderWidth: 1,
          borderColor: c.borderDefault,
        }}
      >
        {hasLogo ? (
          <Image
            source={{ uri: it.image_url }}
            onError={() => setImgErr(true)}
            resizeMode="contain"
            style={{ width: 26, height: 26 }}
            accessibilityIgnoresInvertColors
          />
        ) : (
          <Glyph name="location" color={TINTS[scheme].blue} size={17} />
        )}
      </View>
      <View style={{ flex: 1, gap: 1 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
          <Text numberOfLines={1} style={[headStyle, { color: canOpen ? c.brandLink : c.textPrimary, flexShrink: 1 }]}>
            {title}
          </Text>
          {canOpen ? <Icon name="chevR" color={c.brandLink} size={16} /> : null}
        </View>
        {metaParts.length ? (
          <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>
            {metaParts.join(' · ')}
          </Text>
        ) : null}
      </View>
    </Pressable>
  );
}

function InlineOrgCardBlock({ n }: { n: Node }) {
  const ctx = useContext(RichChatContext);
  const rawId = (n.attrs.id ?? '').trim();
  const it = matchCompanyItem(rawId, ctx.items);
  if (!it) return null;
  // Ақылды гибрид (А нұсқасы): егер осы мекеменің сәйкес тағам/өнімдері бар болса —
  // дәл осы мекеме сипаттамасының астынан оның өз өнімдерінің сырғымалы каруселін шығарамыз!
  const orgProds = productsForOrg(it, ctx.products);
  if (orgProds.length > 0) {
    return (
      <ProductList
        items={orgProds}
        onPhoto={ctx.onPhoto ?? (() => {})}
        onOpenOrg={ctx.onOpenOrg}
        onSelectProduct={ctx.onSelectProduct}
      />
    );
  }
  const kind = toCardModel(it).kind ?? 'none';
  const title = cleanBrandTitle(it.title) || it.title;
  const sub = [
    it.distance_m === undefined ? '' : fmtDist(it.distance_m, it.approx),
    rowAddress(it.address || it.region),
  ].filter(Boolean).join(' · ');
  const handlePress = () => {
    tap(8);
    if (ctx.onPickInlineOrg) ctx.onPickInlineOrg(it);
    else if (ctx.onPickItem) ctx.onPickItem(it);
    else if (ctx.onOpenOrg) ctx.onOpenOrg(it.id, title, it.region || undefined);
  };
  return (
    <ListCard
      onPress={handlePress}
      item={{
        title,
        sub,
        kind,
        place: {
          image: it.image_url || undefined,
          until: it.date_end && kind !== 'stopped' ? t('place.until', { d: it.date_end }) : undefined,
        },
      }}
    />
  );
}

function Block({ n, style }: { n: Node; style?: TextStyle }) {
  const { c, scheme } = useTheme();
  const S = useTextSize();
  const chatCtx = useContext(RichChatContext);
  if (n.tag === 'hr') return <View style={{ height: 1, backgroundColor: c.answerLine }} />;
  if (n.tag === 'cards') return <InlineCardsBlock n={n} />;
  if (n.tag === 'org-card') return <InlineOrgCardBlock n={n} />;
  if (n.tag in HEAD) {
    const headStyle = S.HEAD[n.tag];
    if (n.tag === 'h2' || n.tag === 'h3' || n.tag === 'h4') {
      const matchedOrg = matchCompanyItem(plainOf(n), chatCtx.items);
      if (matchedOrg) {
        return <InlineBrandHeading it={matchedOrg} headStyle={headStyle} />;
      }
    }
    const lead = extractLeadingRich(n.children, false);
    if (lead) {
      const iconSize = Math.round(((headStyle.fontSize as number) ?? 16) * 1.12);
      const topOffset = Math.max(0, Math.round((((headStyle.lineHeight as number) ?? 24) - iconSize) / 2));
      return (
        <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 7 }}>
          <View style={{ marginTop: topOffset }}>
            <Glyph name={lead.meta.glyph} color={TINTS[scheme][lead.meta.tint]} size={iconSize} />
          </View>
          <View style={{ flex: 1 }}>
            <Blocks nodes={lead.rest} style={headStyle} />
          </View>
        </View>
      );
    }
    return <Blocks nodes={n.children} style={headStyle} />;
  }
  if (n.tag === 'ul' || n.tag === 'ol') return <List n={n} style={style} />;
  if (n.tag === 'blockquote') return <Callout n={n} style={style} />;
  if (n.tag === 'pre') return <Code n={n} />;
  if (n.tag === 'table') return <Table n={n} />;
  if (n.tag === 'details') return <Details n={n} />;
  return <Blocks nodes={n.children} style={style} />;
}

// Белгі мәтіннің сол жағында бөлек тұрады, мәтіннің келесі жолдары өзінің басымен тураланады.
function List({ n, style, depth = 0 }: { n: Node; style?: TextStyle; depth?: number }) {
  const { c, scheme } = useTheme();
  const { fontScale } = useWindowDimensions();
  const S = useTextSize();
  const items = n.children.filter((k): k is Node => typeof k !== 'string' && k.tag === 'li');
  const start = parseInt(n.attrs.start ?? '1', 10) || 1;
  const maxDigits = String(start + Math.max(0, items.length - 1)).length;
  const isList = (k: Node | string | undefined): k is Node => typeof k === 'object' && (k.tag === 'ul' || k.tag === 'ol');
  const ulLeads = n.tag === 'ul' ? items.map((li) => extractLeadingRich(li.children.filter((k) => !isList(k)), true)) : null;
  const hasRichBullet = !!ulLeads?.some(Boolean);
  const iconSize = Math.round(17 * S.z);
  const lh = (style?.lineHeight ?? S.LINE.lineHeight ?? 24) as number;
  const indent = n.tag === 'ol'
    ? Math.max(LIST.olIndent, Math.ceil((maxDigits * 10 + 16) * fontScale * S.z))
    : hasRichBullet
      ? Math.max(LIST.indent, Math.round(25 * S.z))
      : LIST.indent;
  return (
    <View>
      {items.map((li, i) => {
        const inner = li.children.filter((k) => !isList(k)), nested = li.children.filter(isList);
        const lead = ulLeads?.[i] ?? null;
        const after = i === 0 ? 0 : items[i - 1].children.some(isList) ? LIST.nested + 4 : LIST.itemGap;
        const solidDot = depth <= 1;
        return (
          <View key={i} style={{ paddingLeft: indent, marginTop: after }}>
            {n.tag === 'ol'
              ? <Text style={[S.LINE, style, { position: 'absolute', left: indent - LIST.number - 44, top: 0, width: 44, textAlign: 'right', fontFamily: font.regular, color: c.textPrimary, opacity: 0.9 }]}>{start + i}.</Text>
              : lead
                ? (
                  <View style={{ position: 'absolute', left: 0, top: Math.max(0, Math.round((lh - iconSize) / 2)) }}>
                    <Glyph name={lead.meta.glyph} color={TINTS[scheme][lead.meta.tint]} size={iconSize} />
                  </View>
                )
                : (
                  <View style={{
                    position: 'absolute', left: LIST.dotX - LIST.dot / 2, top: (LIST.dotY - LIST.dot / 2) * fontScale * S.z,
                    width: LIST.dot, height: LIST.dot, borderRadius: LIST.dot,
                    backgroundColor: solidDot ? c.textPrimary : 'transparent',
                    opacity: solidDot ? 0.88 : 1,
                    borderWidth: solidDot ? 0 : 1.3, borderColor: c.textSecondary,
                  }} />
                )}
            <Blocks nodes={lead ? lead.rest : inner} style={style} />
            {nested.map((k, j) => <View key={j} style={{ marginTop: LIST.nested, marginLeft: depth === 0 ? 4 : 2 }}><List n={k} style={style} depth={depth + 1} /></View>)}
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
  const selectable = useSelectable();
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
      <Text selectable={selectable} selectionColor={c.select} style={{ ...S.CODE, color: c.textPrimary, padding: 12 }}>{text}</Text>
    </View>
  );
}

const cellsOf = (tr: Node) => tr.children.filter((k): k is Node => typeof k !== 'string' && (k.tag === 'td' || k.tag === 'th'));

function Cell({ n, style }: { n: Node; style: TextStyle }) {
  const { c } = useTheme();
  const S = useTextSize();
  const status = n.tag === 'td' ? wholeStatus(plainOf(n)) : null;
  if (!status) return <Blocks nodes={n.children} style={style} />;
  return (
    <View style={{ gap: 2 }}>
      <Status kind={status.kind} text={status.text} />
      {status.sub ? <Text style={{ fontFamily: font.regular, fontSize: Math.round(12 * S.z), lineHeight: Math.round(16 * S.z), color: c.textSecondary }}>{status.sub}</Text> : null}
    </View>
  );
}

// Кесте торлы, бас жолы сұр, жолдары нәзік кезектеседі. Экранға сыймаса, көлденең сырғиды.
function Table({ n }: { n: Node }) {
  const { c } = useTheme();
  const { width: screen, fontScale } = useWindowDimensions();
  const S = useTextSize();
  const [box, setBox] = useState(screen - 32);
  const [at, setAt] = useState({ left: false, right: true });
  const full = n.full ?? n;
  const { widths, tight } = useMemo(() => gridOf(nodesOf(full, ['tr']).map((tr) => cellsOf(tr).map((x) => {
    const status = x.tag === 'td' ? wholeStatus(plainOf(x)) : null;
    return status ? statusWidth(status.text, fontScale * S.z, status.sub) : plainOf(x).trim();
  })), box, fontScale * S.z), [full, box, fontScale, S]);
  const rows = nodesOf(n, ['tr']).map(cellsOf).filter((r) => r.length);
  if (!rows.length) return null;
  const hasHead = rows[0].every((x) => x.tag === 'th');
  const line = tight ? S.TABLE_TIGHT : S.TABLE_LINE;
  const total = widths.reduce((a, b) => a + b, 0);
  const wide = total > box + 1;
  const table = (
    <View style={{ width: total, borderRadius: CELL.radius, borderWidth: 1, borderColor: c.borderDefault, overflow: 'hidden' }}>
      {rows.map((r, i) => {
        const head = i === 0 && hasHead;
        const dataIdx = hasHead ? i - 1 : i;
        const rowBg = head ? c.bgSurface2 : dataIdx % 2 === 1 ? c.bgSurface : 'transparent';
        return (
          <View key={i} style={{ flexDirection: 'row', backgroundColor: rowBg, borderTopWidth: i ? 1 : 0, borderTopColor: c.borderDefault }}>
            {widths.map((w, j) => {
              const cellStyle = head
                ? { ...line, fontFamily: font.semibold, color: c.textPrimary }
                : hasHead && j === 0 && widths.length >= 2
                  ? { ...line, fontFamily: font.medium, color: c.textSecondary }
                  : line;
              return (
                // Екі шеттегі бағаннан сыртқы жиектің қалыңдығы алынады.
                <View key={j} style={{ width: w - (j === 0 ? 1 : 0) - (j === widths.length - 1 ? 1 : 0), justifyContent: 'center', paddingHorizontal: tight ? CELL.tightX : CELL.x, paddingVertical: CELL.y, borderLeftWidth: j ? 1 : 0, borderLeftColor: head ? c.answerHeadLine : c.borderDefault }}>
                  {r[j] ? <Cell n={r[j]} style={cellStyle} /> : null}
                </View>
              );
            })}
          </View>
        );
      })}
    </View>
  );
  return (
    <View onLayout={(e) => { const w = e.nativeEvent.layout.width; if (Math.abs(w - box) > 1) setBox(w); }}>
      <View>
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
      {wide && at.right ? <Text style={{ fontFamily: font.medium, fontSize: Math.round(11 * S.z), lineHeight: Math.round(14 * S.z), color: c.textTertiary, textAlign: 'right', marginTop: 4, paddingRight: 4 }}>{t('table.swipe')}</Text> : null}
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
  const { c, scheme } = useTheme();
  const S = useTextSize();
  const [open, setOpen] = useState(false);
  const summary = n.children.find((k): k is Node => typeof k !== 'string' && k.tag === 'summary');
  const lead = summary ? extractLeadingRich(summary.children, true) : null;
  return (
    <View style={{ borderRadius: 14, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface, overflow: 'hidden' }}>
      <Pressable onPress={() => setOpen((v) => !v)} accessibilityRole="button" accessibilityState={{ expanded: open }}
        style={({ pressed }) => ({ flexDirection: 'row', gap: 8, alignItems: 'center', paddingHorizontal: 14, paddingVertical: 11, opacity: dimmed(pressed) })}>
        {lead ? <Glyph name={lead.meta.glyph} color={TINTS[scheme][lead.meta.tint]} size={Math.round(17 * S.z)} /> : null}
        <View style={{ flex: 1 }} pointerEvents="none"><Blocks nodes={lead ? lead.rest : (summary?.children ?? [])} style={{ ...S.TABLE_LINE, fontFamily: font.semibold }} /></View>
        <View style={{ transform: [{ rotate: open ? '-90deg' : '90deg' }] }}><Icon name="chevR" color={c.textSecondary} size={16} /></View>
      </Pressable>
      {open ? <View style={{ borderTopWidth: 1, borderTopColor: c.borderDefault, paddingHorizontal: 14, paddingTop: 10, paddingBottom: 12 }}><Blocks nodes={n.children.filter((k) => k !== summary)} /></View> : null}
    </View>
  );
}
