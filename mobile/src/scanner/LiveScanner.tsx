// Ш-018: тірі камера. Қаптамадағы бренд жазуына не штрих-кодқа бөлек «ұяшық» жабысады, статусы ұяшық үстінде тұрады,
// базада бар болса астында карточка шыға келеді; өнім кадрдан кетсе, белгілері де өшеді.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Dimensions, Image, Linking, Pressable, ScrollView, Text, useWindowDimensions, Vibration, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { BarcodeScanningResult, CameraView, useCameraPermissions } from 'expo-camera';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { Key, t } from '../i18n';
import { api, ApiItem, ApiProduct, Verdict } from '../api/client';
import { careful } from './careful';
import { Icon } from '../components/Icon';
import { useTabSpace } from '../components/TabBar';
import { toneColors, Tone } from '../components/AnswerCard';
import { toCardModel } from '../components/cardModel';
import { CameraDenied } from '../states/StateParts';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { chatStore } from '../chat/store';
import { ask } from '../chat/send';
import { ScanCell, ScanLabel } from './ScanParts';
import HalalOcr, { OcrFrame, OcrMove, OcrProducts } from '../../modules/halal-ocr';
import { BaseItem, loadCompanies, offlineStore, useOffline } from '../offline';
import { BrandIndex, buildBrands, findBrands } from './brands';
import { Box, inside, sameThing } from './boxes';
import { cloudConsent, useCloudConsent } from './cloudConsent';
import { identifyProduct } from '../api/client';
import { installId } from '../chat/installId';
import type { ScanTone } from './scanTheme';
import { ScanRecord, scanStore } from './scanStore';
import { productAsk, productView } from '../products/model';
import { ProductBadge, ProductPhoto } from '../products/ProductList';

// product — штрихкоды бойынша дәл табылған тауар; why — брендтің кей тауары халал емес болса, соның түсіндірмесі.
type Found = { tone: ScanTone; item?: ApiItem & { image_url?: string }; product?: ApiProduct; why?: Key; error?: boolean; brand?: boolean; label?: Key; text?: string; hidden?: boolean };
type Track = { code: string; x: number; y: number; w: number; h: number; seen: number; read?: number; held?: boolean; centre?: boolean }; // held: ұяшықты телефондағы бақылаушы ұстап тұр

const LOST_MS = 650;        // осынша уақыт көрінбесе, ұяшық өшеді
const WARM_MS = 120_000;    // табтан шыққан соң камера осынша уақыт дайын тұрады (қайта ашу лезде)
const MAX_TRACKS = 4;
const LOST_TEXT_MS = 1400;  // жазу баяуырақ оқылады; баяу телефонда бұдан да ұзарады (pace)
const REFIND_MS = 3_500;      // тауар осынша уақыт қайта табылмаса, ұяшығы өшеді
const ASK_MAX = 3;            // серверге бір мезгілде кететін сұрау
const ASK_TRIES = 3;          // атауы көрінбеген тауарды қайта сұрау саны
const REREAD_MS = 12_000;    // бақылауда тұрса да, осы уақыт ішінде бір рет қайта оқылмаса, өшеді
const CONFIRM_MS = 2500;    // бренд осы уақыт ішінде екі кадрда оқылса ғана көрсетіледі
const LABEL: Record<ScanTone, Key> = { searching: 'scan.searching', halal: 'scan.maybeHalal', soon: 'scan.soon', expired: 'scan.expired', missing: 'scan.notFound' };

const toneOfItem = (item?: ApiItem): ScanTone => {
  if (!item) return 'missing';
  const m = toCardModel(item);
  return m.tone === 'halal' ? 'halal' : m.tone === 'warn' || m.tone === 'doubt' ? 'soon' : 'expired';
};

const foundProduct = (p: ApiProduct): Found => {
  const v = productView(p);
  return { product: p, text: v.short, tone: v.tone === 'halal' ? 'halal' : v.tone === 'warn' || v.tone === 'doubt' ? 'soon' : 'expired' };
};
const productRecord = (p: ApiProduct): Pick<ScanRecord, 'title' | 'tone'> => {
  const { tone } = productView(p);
  return { title: productAsk(p), tone: p.status === 'pork' ? 'pork' : tone === 'halal' ? 'halal' : tone === 'warn' ? 'soon' : tone === 'expired' ? 'expired' : tone === 'doubt' ? 'check' : 'missing' };
};
/** Бренд базада бар, бірақ тауарларының бәрі бірдей емес (бірі халал, бірінде шошқа еті көрсетілген): бүкіл брендке «халал» делінбейді. */
const WHY: Partial<Record<Verdict, Key>> = { mixed: 'scan.mixed', pork: 'scan.porkBrand', expired: 'scan.expiredBrand', none: 'scan.noProof', unclear: 'scan.noProof' };
const byBrand = (f: Found, v?: Verdict): Found => {
  const why = v && f.tone !== 'expired' && WHY[v];
  return why ? { ...f, why, tone: v === 'expired' ? 'expired' : 'soon', label: v === 'expired' ? 'scan.expired' : 'scan.verify' } : f;
};
const recordTone = (f: Found): ScanRecord['tone'] => (f.tone === 'searching' ? 'missing' : f.why && f.tone === 'soon' ? 'check' : f.tone);

const NO_FRAMES = 'no camera frames';

export function LiveScanner() {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  const space = useTabSpace();
  const { width } = useWindowDimensions();
  const [perm, request] = useCameraPermissions();
  const [camera, setCamera] = useState(false); // камера қосулы ма
  const [focused, setFocused] = useState(false);
  const [torch, setTorch] = useState(false);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [found, setFound] = useState<Record<string, Found>>({});
  const offline = useOffline();
  const [preparing, setPreparing] = useState(false);
  const brands = useRef<BrandIndex<BaseItem> | null>(null);
  const builtFor = useRef<string | number | undefined>(undefined); // brands базаның қай нұсқасынан жасалған
  const maybe = useRef(new Map<string, number>()); // бір рет көрінген, әлі расталмаған брендтер
  const size = useRef({ w: 0, h: 0 });
  const [reader, setReader] = useState<'wait' | 'ok' | 'text' | { problem: string }>('wait'); // жазу оқудың күйі: экрандағы нұсқау осыдан
  const [baseFail, setBaseFail] = useState(false);
  const consent = useCloudConsent();
  const pending = useRef<{ box: Box; at: number }[]>([]); // бір рет қана көрінген тауарлар
  const recent = useRef<{ box: Box; found: Found; at: number }[]>([]); // жаңа ғана жоғалған тауар қайта табылса, қайта сұралмайды
  const asks = useRef(new Map<string, number>());
  const flying = useRef(0);
  const nextId = useRef(1);
  const blind = useRef({ since: 0, triedAt: 0 }); // табушы ештеңе көрмей тұрған уақыт
  const textAt = useRef(0); // кадрда жазу соңғы рет қашан көрінді
  const lastHit = useRef(0);
  const ms = useRef({ fast: '–', deep: '–' });
  const movers = useRef(new Map<string, (x: number, y: number) => void>()); // ұяшықты React-ті қайта салмай жылжытады
  const [speed, setSpeed] = useState(''); // УАҚЫТША: бір кадрды оқу уақыты, нақты телефонда өлшеу үшін
  const pace = useRef(0); // осы телефонда бір кадр неше мс оқылады
  const view = useRef({ k: 1, fw: 1080, fh: 1440 });
  const live = useRef(new Map<string, Track>());
  const results = useRef(new Map<string, Found>());
  const asked = useRef(false);
  const cool = useRef<ReturnType<typeof setTimeout> | null>(null);
  const painted = useRef(0);

  useFocusEffect(useCallback(() => {
    careful.refresh();
    if (cool.current) clearTimeout(cool.current);
    setFocused(true);
    setCamera(true);
    return () => {
      setFocused(false);
      setTorch(false);
      live.current.clear();
      setTracks([]);
      cool.current = setTimeout(() => setCamera(false), WARM_MS);
    };
  }, []));
  useEffect(() => () => { if (cool.current) clearTimeout(cool.current); }, []);
  // Камера рұқсаты тек сканер беті ашылғанда сұралады (бет фонда алдын ала салынады).
  useFocusEffect(useCallback(() => {
    if (perm && !perm.granted && perm.canAskAgain && !asked.current) { asked.current = true; request(); }
  }, [perm, request]));

  const lookup = useCallback(async (code: string) => {
    const known = results.current.get(code);
    if (known && !known.error) return;
    const put = (f: Found) => { results.current.set(code, f); setFound((v) => ({ ...v, [code]: f })); };
    put({ tone: 'searching' });
    try {
      const { candidates, products } = await api.barcode(code);
      if (products?.[0]) {
        put(foundProduct(products[0]));
        scanStore.add({ code, at: Date.now(), ...productRecord(products[0]) });
        Vibration.vibrate(30);
        return;
      }
      const item = candidates?.[0];
      const tone = toneOfItem(item);
      put({ tone, item });
      scanStore.add({ code, at: Date.now(), title: item?.title ?? code, tone: tone === 'searching' ? 'missing' : tone });
      Vibration.vibrate(30);
    } catch {
      put({ tone: 'missing', error: true });
    }
  }, []);

  const paint = () => { painted.current = Date.now(); setTracks([...live.current.values()]); };
  const onScan = ({ data, bounds }: BarcodeScanningResult) => {
    if (!/^\d{6,14}$/.test(data) || !bounds?.size) return;
    // Код тауар ұяшығының ішінде болса, бөлек ұяшық салынбайды: нәтижесі сол тауарға беріледі.
    const owner = ownerOf(bounds.origin.x + bounds.size.width / 2, bounds.origin.y + bounds.size.height / 2);
    if (owner) {
      // Штрихкод дәл тауарды білдіреді, сондықтан бренд бойынша табылғаннан жоғары тұрады.
      const give = () => { const r = results.current.get(data), now = results.current.get(owner); if ((r?.product && now?.product !== r.product) || (r?.item && !now?.item && !now?.product)) settle(owner, r); };
      if (results.current.has(data)) give(); else lookup(data).then(give);
      return;
    }
    const known = live.current.get(data);
    if (!known && live.current.size >= MAX_TRACKS) return;
    const w = Math.max(bounds.size.width + 36, 140), h = Math.max(bounds.size.height + 64, 124);
    live.current.set(data, { code: data, w, h, x: bounds.origin.x + bounds.size.width / 2 - w / 2, y: bounds.origin.y + bounds.size.height / 2 - h / 2, seen: Date.now() });
    if (!known) { lookup(data); paint(); }
    else if (Date.now() - painted.current > 60) paint();
  };
  // Кадрдан шыққан өнімнің белгілерін алып тастаймыз.
  useEffect(() => {
    if (!focused) return;
    const timer = setInterval(() => {
      let changed = false;
      live.current.forEach((tr, code) => { if (Date.now() - tr.seen > (!/^\d/.test(code) ? Math.max(LOST_TEXT_MS, tr.held ? 0 : pace.current * 2.5) : LOST_MS)) { forget(code); HalalOcr?.drop(code); changed = true; } });
      if (changed) paint();
    }, 150);
    return () => clearInterval(timer);
  }, [focused]); // eslint-disable-line react-hooks/exhaustive-deps

  // Бренд базасы телефонда тұрады; жоқ болса, бірінші ашқанда өзі жүктеледі (шамамен 2 МБ).
  useEffect(() => {
    if (!HalalOcr || !focused || (brands.current && builtFor.current === offline?.version)) return;
    let gone = false;
    (async () => {
      let list = await loadCompanies();
      if (!list?.length) {
        setPreparing(true);
        try { await offlineStore.download(); list = await loadCompanies(); } catch { if (!gone) setBaseFail(true); }
        if (!gone) setPreparing(false);
      }
      if (gone) return;
      if (!list?.length) { setBaseFail(true); return; }
      setBaseFail(false);
      brands.current = buildBrands(list);
      builtFor.current = offline?.version;
      results.current.forEach((_, code) => { if (code.startsWith('brand:') && !live.current.has(code)) results.current.delete(code); });
    })();
    return () => { gone = true; setPreparing(false); };
  }, [focused, offline?.version]);

  const reading = focused && !!perm?.granted;
  useEffect(() => {
    if (!HalalOcr || !reading) return;
    setReader('wait');
    const sub = HalalOcr.addListener('onText', (f) => { clearTimeout(silent); onText(f); });
    const move = HalalOcr.addListener('onMove', onMove);
    const prod = HalalOcr.addListener('onProducts', (p) => { clearTimeout(silent); setReader((v) => (v === 'wait' || (typeof v === 'object' && v.problem === NO_FRAMES) ? 'ok' : v)); onProducts(p); });
    const crop = HalalOcr.addListener('onCrop', (x) => { askServer(x.id, x.jpeg); });
    const bad = HalalOcr.addListener('onProblem', (p) => { clearTimeout(silent); setReader({ problem: `${p.stage}: ${p.message}` }); });
    const silent = setTimeout(() => setReader({ problem: NO_FRAMES }), 12_000);
    HalalOcr.start();
    return () => { clearTimeout(silent); sub.remove(); move.remove(); prod.remove(); crop.remove(); bad.remove(); pending.current = []; asks.current.clear(); HalalOcr!.stop(); maybe.current.clear(); };
  }, [reading]); // eslint-disable-line react-hooks/exhaustive-deps

  const settle = (code: string, f: Found) => { results.current.set(code, f); setFound((v) => ({ ...v, [code]: f })); };
  const ownerOf = (x: number, y: number) => {
    for (const [code, tr] of live.current) if (code.startsWith('p:') && inside(tr, x, y)) return code;
    return null;
  };
  const forget = (code: string) => {
    const tr = live.current.get(code), f = results.current.get(code);
    if (tr && f && code.startsWith('p:') && f.tone !== 'searching') recent.current = [...recent.current.slice(-5), { box: { ...tr }, found: f, at: Date.now() }];
    if (code.startsWith('p:')) { results.current.delete(code); asks.current.delete(code); }
    return live.current.delete(code);
  };

  // Серверден тану: бір тауарға бір рет, анық кадр келгенде. Келісімсіз ешқашан жіберілмейді.
  const wantCrop = (code: string) => {
    const tr = live.current.get(code), f = results.current.get(code);
    if (!tr || cloudConsent.get() !== 'yes' || (f && (f.tone !== 'searching' || f.hidden))) return;
    if ((asks.current.get(code) ?? 0) >= ASK_TRIES) return;
    if (flying.current >= ASK_MAX) { setTimeout(() => wantCrop(code), 600); return; }
    const { k, fw, fh } = view.current;
    HalalOcr?.crop(code, tr.w / k / fw, tr.h / k / fh);
  };
  const askServer = async (code: string, jpeg: string) => {
    const f = results.current.get(code);
    if (!live.current.has(code) || (f && f.tone !== 'searching') || cloudConsent.get() !== 'yes') return;
    asks.current.set(code, (asks.current.get(code) ?? 0) + 1);
    flying.current++;
    try {
      const r = await identifyProduct(jpeg, await installId());
      const had = results.current.get(code);
      if (!live.current.has(code) || had?.item || had?.product) return; // телефон бұрын тапты не тауар кетті
      const { seen, match, item } = r;
      if (item && (match === 'brand' || match === 'maker' || match === 'link')) {
        const f = byBrand({ tone: toneOfItem(item), item, brand: true }, r.studied?.verdict);
        settle(code, f);
        scanStore.add({ code: `brand:${item.id}`, at: Date.now(), title: item.title, tone: recordTone(f) });
        Vibration.vibrate(30);
      } else if (!seen.is_product) {
        settle(code, { tone: 'searching', hidden: true }); // қол, сөре, еден: ұяшық көрсетілмейді
      } else if (!seen.brand) {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: 'scan.unread' });
        if (!last) setTimeout(() => wantCrop(code), 2500);
      } else if (match === 'guess' || seen.halal_mark === 'qmdb') {
        // Дәлел жеткіліксіз не белгісі бар, бірақ базада жоқ: ешқашан жасыл болмайды.
        settle(code, { tone: 'soon', label: 'scan.verify' });
      } else {
        settle(code, { tone: 'missing' });
        scanStore.add({ code: `brand:${seen.brand}`, at: Date.now(), title: seen.brand, tone: 'missing' });
      }
    } catch {
      if (live.current.has(code) && !results.current.get(code)?.item && !results.current.get(code)?.product) {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: last ? 'scan.error' : 'scan.checking' });
        if (!last) setTimeout(() => wantCrop(code), 2000);
      }
    } finally { flying.current--; }
  };
  useEffect(() => { if (consent === 'yes') live.current.forEach((_, code) => { if (code.startsWith('p:')) wantCrop(code); }); }, [consent]); // eslint-disable-line react-hooks/exhaustive-deps

  // Кез келген тауар: екі рет қатар табылса, ұяшық жабысады (не екені кейін анықталады).
  const onProducts = (p: OcrProducts) => {
    const { vw, vh, k, ox, oy } = fit(p.width, p.height);
    const now = Date.now();
    let fresh = false;
    const seenBoxes: { box: Box; at: number }[] = [];
    // Тауар бүкіл экранды толтырса, табушы оны көрмейді. Жазу көрініп тұрса, экранның ортасын тауар деп аламыз.
    const list = p.boxes;
    if (list.length || live.current.size) blind.current.since = 0;
    else if (!blind.current.since) blind.current.since = now;
    else if (now - blind.current.since > 900 && now - textAt.current < 2500 && now - blind.current.triedAt > 8000) {
      blind.current.triedAt = now;
      const box: Box = { x: vw * 0.12, y: vh * 0.16, w: vw * 0.76, h: vh * 0.5 };
      const code = `p:${nextId.current++}`;
      const held = !!HalalOcr?.follow(code, p.shot, [(vw / 2 - ox) / k / p.width, (box.y + box.h / 2 - oy) / k / p.height, 0.4, 0.3]);
      live.current.set(code, { code, ...box, seen: now, read: now, held, centre: true });
      settle(code, { tone: 'searching', label: 'scan.checking' });
      wantCrop(code);
      fresh = true;
    }
    for (const [l, tp, r, b] of list) {
      const box: Box = { x: l * p.width * k + ox, y: tp * p.height * k + oy, w: (r - l) * p.width * k, h: (b - tp) * p.height * k };
      const cx = box.x + box.w / 2, cy = box.y + box.h / 2, share = (box.w * box.h) / (vw * vh);
      if (share < 0.015 || share > 0.85 || cx < 0 || cy < 0 || cx > vw || cy > vh) continue;
      const hold = (code: string) => !!HalalOcr?.follow(code, p.shot, [(l + r) / 2, (tp + b) / 2, (r - l) * 0.6, (b - tp) * 0.6]);
      const mine = [...live.current].find(([code, tr]) => code.startsWith('p:') && sameThing(tr, box));
      if (mine) {
        const [code, tr] = mine;
        if (now - (tr.read ?? 0) > 900 || !tr.held) tr.held = hold(code);
        const mx = tr.x + tr.w / 2, my = tr.y + tr.h / 2;
        // Рамка секіріп тұрмауы үшін өлшемі біртіндеп жақындайды.
        tr.w += (box.w - tr.w) * 0.4; tr.h += (box.h - tr.h) * 0.4;
        tr.x = mx - tr.w / 2; tr.y = my - tr.h / 2;
        if (!tr.held) { tr.x = box.x; tr.y = box.y; }
        tr.seen = now; tr.read = now; fresh = true;
        continue;
      }
      if (!pending.current.some((q) => now - q.at < 1500 && sameThing(q.box, box))) { seenBoxes.push({ box, at: now }); continue; }
      if (live.current.size >= MAX_TRACKS) continue;
      const code = `p:${nextId.current++}`;
      live.current.set(code, { code, ...box, seen: now, read: now, held: hold(code) });
      const old = recent.current.find((q) => now - q.at < 2500 && sameThing(q.box, box));
      settle(code, old ? old.found : { tone: 'searching', label: 'scan.checking' });
      if (!old) wantCrop(code);
      fresh = true;
    }
    pending.current = [...pending.current.filter((q) => now - q.at < 1500), ...seenBoxes].slice(-12);
    if (fresh) paint();
  };

  // Камера кадры экранды толтырып тұрады (артығы шетінен қиылады): кадр нүктесі → экран нүктесі.
  const fit = (fw: number, fh: number) => {
    // Өлшем оқиғасы келмей қалса да, терезе өлшемі бар: жазу ешқашан үнсіз лақтырылмайды.
    const win = Dimensions.get('window');
    const vw = size.current.w || win.width, vh = size.current.h || win.height;
    const k = Math.max(vw / fw, vh / fh);
    view.current = { k, fw, fh };
    return { vw, vh, k, ox: (vw - fw * k) / 2, oy: (vh - fh * k) / 2 };
  };
  // Экран шетінде ұяшық пен жазуы сыртқа шығып кетпейді.
  const cellX = (cx: number, w: number, vw: number) => (w + 12 < vw ? Math.min(Math.max(cx - w / 2, 6), vw - w - 6) : cx - w / 2);

  // Секундына ~20 рет: бақылаушы ұяшықты тауармен бірге жылжытады, оқуды күтпейді.
  const onMove = (m: OcrMove) => {
    const { vw, k, ox, oy } = fit(m.width, m.height);
    const now = Date.now();
    m.ids.forEach((code, i) => {
      const tr = live.current.get(code);
      if (!tr) { HalalOcr?.drop(code); return; }
      const mx = m.at[2 * i] * m.width * k + ox;
      tr.x = code.startsWith('p:') ? mx - tr.w / 2 : cellX(mx, tr.w, vw);
      tr.y = m.at[2 * i + 1] * m.height * k + oy - tr.h / 2;
      if (now - (tr.read ?? 0) < (code.startsWith('p:') && !tr.centre ? REFIND_MS : REREAD_MS)) tr.seen = now;
      movers.current.get(code)?.(tr.x, tr.y);
    });
    let gone = false;
    m.lost.forEach((code) => { gone = forget(code) || gone; });
    if (gone) paint();
  };

  const onText = (f: OcrFrame) => {
    const index = brands.current;
    const { vw, vh, k, ox, oy } = fit(f.width, f.height);
    const now = Date.now();
    if (f.reader === 'deep') pace.current = f.ms;
    ms.current[f.reader] = (f.ms / 1000).toFixed(1);
    setSpeed(`${ms.current.fast} / ${ms.current.deep}`);
    if (!index) { setReader('ok'); return; }
    let fresh = false;
    if (f.lines.some((l) => l.score > 0.5 && l.text.trim().length > 2)) textAt.current = now;
    const hits = findBrands(f.lines, index);
    if (hits.length) lastHit.current = now;
    if (f.reader === 'deep' || hits.length) setReader(now - lastHit.current > 2000 && f.lines.some((l) => l.score > 0.8 && l.text.length > 3) ? 'text' : 'ok');
    for (const hit of hits) {
      const code = `brand:${hit.key}`;
      const known = live.current.get(code);
      if (!known) {
        const first = maybe.current.get(code);
        maybe.current.set(code, now);
        // Дәл әрі анық оқылған атау бірден шығады; күмәнділеу екі кадрда расталуы керек.
        const sure = hit.exact && hit.line.score >= (f.reader === 'fast' ? 0.6 : 0.8); // ML Kit сенімділікті төменірек бағалайды
        if (live.current.size >= MAX_TRACKS) continue;
        if (!sure && (first === undefined || now - first > Math.max(CONFIRM_MS, pace.current * 2.5))) continue;
      }
      const xs = [0, 2, 4, 6].map((i) => hit.line.corners[i] * k + ox), ys = [1, 3, 5, 7].map((i) => hit.line.corners[i] * k + oy);
      const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      if (cx < 0 || cy < 0 || cx > vw || cy > vh) continue;
      // Телефон атауды тауар ұяшығының ішінен оқыды: серверді күтпей, сол ұяшықтың өзін бояймыз.
      const owner = ownerOf(cx, cy);
      if (owner) {
        if (known) { live.current.delete(code); HalalOcr?.drop(code); fresh = true; }
        if (!results.current.get(owner)?.item && !results.current.get(owner)?.product) {
          const rows = index.rows.get(hit.key)!;
          const item = rows.find((r) => r.status === 'active') ?? rows[0];
          const f = byBrand({ tone: toneOfItem(item), item, brand: true }, careful.of(item.id));
          settle(owner, f);
          scanStore.add({ code: `brand:${item.id}`, at: now, title: item.title, tone: recordTone(f) });
          Vibration.vibrate(30);
        }
        continue;
      }
      const w = Math.max(Math.max(...xs) - Math.min(...xs) + 40, 140), h = Math.max(Math.max(...ys) - Math.min(...ys) + 56, 116);
      const held = !!HalalOcr?.follow(code, f.shot, [(cx - ox) / k / f.width, (cy - oy) / k / f.height, (Math.max(...xs) - Math.min(...xs)) / k / f.width, (Math.max(...ys) - Math.min(...ys)) / k / f.height]);
      // Оқу біткенше камера жылжып кетеді: бақылаудағы ұяшықтың орнын ескі кадрдан емес, бақылаушыдан аламыз.
      const stay = held && known?.held;
      live.current.set(code, { code, w, h, x: stay ? known.x + (known.w - w) / 2 : cellX(cx, w, vw), y: stay ? known.y + (known.h - h) / 2 : cy - h / 2, seen: now, read: now, held });
      fresh = true;
      if (!results.current.has(code)) {
        // Бір брендтің бірнеше жазбасы болса, қолданыстағы сертификат бірінші алынады.
        const rows = index.rows.get(hit.key)!;
        const item = rows.find((r) => r.status === 'active') ?? rows[0];
        const found = byBrand({ tone: toneOfItem(item), item, brand: true }, careful.of(item.id));
        results.current.set(code, found);
        setFound((v) => ({ ...v, [code]: found }));
        scanStore.add({ code: `brand:${item.id}`, at: now, title: item.title, tone: recordTone(found) });
      }
      if (!known) Vibration.vibrate(30);
    }
    if (fresh) paint();
  };

  const askChat = (q: string) => { chatStore.newChat(); router.navigate('/chat'); ask(q); };

  if (!perm) return <View style={{ flex: 1, backgroundColor: '#000' }} />;
  if (!perm.granted) {
    return (
      <View style={{ flex: 1, backgroundColor: '#111111', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
        <CameraDenied onSettings={() => (perm.canAskAgain ? request() : Linking.openSettings())} />
      </View>
    );
  }
  const round = (icon: 'bolt' | 'chevL20', label: string, on: () => void, lit?: boolean) => (
    <Pressable onPress={on} accessibilityRole="button" accessibilityLabel={label}
      style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: lit ? '#ffffff' : 'rgba(0,0,0,0.45)', alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={icon} color={lit ? '#000000' : '#ffffff'} size={18} />
    </Pressable>
  );
  // Карточка: кадрда тұрған және базадан табылғандар.
  const codes = tracks.map((x) => x.code);
  const hint = !HalalOcr ? t('scan.hint') : preparing ? t('scan.base') : baseFail ? t('scan.baseFail')
    : typeof reader === 'object' ? `${t('scan.readFail')} (${reader.problem})` : t(reader === 'wait' ? 'scan.warm' : 'scan.hintText') + (reader !== 'wait' && speed ? ` · ${speed} с` : '');
  const idOf = (code: string) => found[code]?.product?.id ?? found[code]?.item?.id;
  const cards = codes.filter((code, i) => idOf(code) && codes.findIndex((x) => idOf(x) === idOf(code)) === i);
  return (
    <View style={{ flex: 1, backgroundColor: '#000' }}>
      <View pointerEvents="none" style={{ position: 'absolute', inset: 0 }} onLayout={(e) => { size.current = { w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height }; }} />
      {camera ? (
        <CameraView style={{ position: 'absolute', inset: 0 }} facing="back" enableTorch={torch}
          onBarcodeScanned={focused ? onScan : undefined}
          barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'upc_e'] }} />
      ) : null}
      {tracks.map((tr) => {
        const f = found[tr.code];
        if (f?.hidden) return null;
        return <Frame key={tr.code} movers={movers.current} tr={tr} tone={f?.tone ?? 'searching'} label={f?.text ?? t(f?.label ?? (f?.error ? 'scan.error' : LABEL[f?.tone ?? 'searching']))} />;
      })}
      <View style={{ position: 'absolute', left: 14, right: 14, top: insets.top + 8, flexDirection: 'row', justifyContent: 'space-between' }}>
        {round('chevL20', t('prof.back'), () => router.navigate('/chat'))}
        {round('bolt', t('scan.torch'), () => setTorch((v) => !v), torch)}
      </View>

      <View pointerEvents="box-none" style={{ position: 'absolute', left: 10, right: 10, bottom: space + 8, gap: 8 }}>
        {/* Ш-018: біреу — кең, екеу — қатар, үшеу және көп — сырғытып (келесісі шетінен көрініп тұрады). */}
        {cards.length ? (
          <ScrollView horizontal scrollEnabled={cards.length > 2} style={{ flexGrow: 0 }} showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {cards.map((code) => (
              <Card key={code} f={found[code]} narrow={cards.length > 1}
                width={cards.length === 1 ? width - 20 : cards.length === 2 ? (width - 28) / 2 : (width - 28) / 2.25}
                onPress={() => { const { product, item } = found[code]; askChat(product ? productAsk(product) : item!.title); }} />
            ))}
          </ScrollView>
        ) : null}
        {consent === 'unknown' && HalalOcr ? (
          <View style={{ padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.bgBase }}>
            <Text style={{ ...type.chatStrong, color: c.textPrimary }}>{t('scan.cloudTitle')}</Text>
            <Text style={{ ...type.body, color: c.textSecondary }}>{t('scan.cloudText')}</Text>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <View style={{ flex: 1 }}><OutlineButton label={t('scan.cloudNo')} onPress={() => cloudConsent.answer(false)} /></View>
              <View style={{ flex: 1 }}><PrimaryButton label={t('scan.cloudYes')} onPress={() => cloudConsent.answer(true)} /></View>
            </View>
          </View>
        ) : null}
        {!cards.length && !tracks.length ? <Text style={{ ...type.body, textAlign: 'center', color: '#ffffff', textShadowColor: '#000', textShadowRadius: 6 }}>{hint}</Text> : null}
      </View>
    </View>
  );
}

// Ұяшық өніммен бірге жылжиды; қозғалысы жұмсартылған.
function Frame({ tr, tone, label, movers }: { movers: Map<string, (x: number, y: number) => void>; tr: Track; tone: ScanTone; label: string }) {
  const x = useSharedValue(tr.x), y = useSharedValue(tr.y);
  useEffect(() => { x.set(withTiming(tr.x, { duration: 90 })); y.set(withTiming(tr.y, { duration: 90 })); }, [tr.x, tr.y, x, y]);
  useEffect(() => {
    movers.set(tr.code, (nx, ny) => { x.set(withTiming(nx, { duration: 60 })); y.set(withTiming(ny, { duration: 60 })); });
    return () => { movers.delete(tr.code); };
  }, [movers, tr.code, x, y]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateX: x.get() }, { translateY: y.get() }] }));
  const rect = { x: 0, y: 0, w: Math.round(tr.w), h: Math.round(tr.h) };
  return (
    <Animated.View pointerEvents="none" style={[{ position: 'absolute', left: 0, top: 0, width: rect.w, height: rect.h }, st]}>
      <ScanCell frame={rect} tone={tone} />
      <ScanLabel frame={rect} tone={tone} text={label} />
    </Animated.View>
  );
}

function Card({ f, narrow, width, onPress }: { f: Found; narrow: boolean; width: number; onPress: () => void }) {
  const { c } = useTheme();
  const box = { width, flexDirection: narrow ? 'column' : 'row', gap: narrow ? 8 : 12, padding: 12, borderRadius: 18, backgroundColor: c.bgBase, alignItems: narrow ? 'flex-start' : 'center' } as const;
  if (f.product) {
    const v = productView(f.product);
    return (
      <Pressable onPress={onPress} accessibilityRole="button" style={box}>
        <ProductPhoto url={f.product.photos[0]} size={narrow ? 48 : 72} />
        <View style={{ gap: 4, ...(narrow ? { alignSelf: 'stretch' } : { flex: 1 }) }}>
          <Text numberOfLines={2} style={{ ...type.bodyStrong, color: c.textPrimary }}>{f.product.name}</Text>
          <ProductBadge v={v} short={narrow} />
          <Text numberOfLines={narrow ? 6 : 4} style={{ ...type.micro, color: c.textSecondary }}>{v.why}</Text>
        </View>
      </Pressable>
    );
  }
  const item = f.item!;
  const m = toCardModel(item);
  const tone = toneColors(c, f.why ? (f.tone === 'expired' ? 'expired' : 'warn') : (m.tone as Tone));
  const logo = narrow ? 40 : 52;
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={box}>
      {item.image_url ? <Image source={{ uri: item.image_url }} resizeMode="contain" style={{ width: logo, height: logo, borderRadius: 12, backgroundColor: '#ffffff' }} />
        : <View style={{ width: logo, height: logo, borderRadius: 12, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}><Icon name="tabPlaces" color={c.textTertiary} size={22} /></View>}
      <View style={{ gap: 4, ...(narrow ? { alignSelf: 'stretch' } : { flex: 1 }) }}>
        <Text numberOfLines={1} style={{ ...type.chatStrong, color: c.textPrimary }}>{m.title}</Text>
        <View style={{ alignSelf: 'flex-start', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, backgroundColor: tone.bg }}>
          <Text numberOfLines={1} style={{ ...type.labelStrong, color: tone.fg }}>{t(f.label ?? LABEL[toneOfItem(item)])}</Text>
        </View>
        <Text numberOfLines={narrow ? 5 : 2} style={{ ...type.micro, color: c.textSecondary }}>{t(f.why ?? (f.brand ? 'scan.brandOnly' : 'scan.possible'))}</Text>
      </View>
    </Pressable>
  );
}
