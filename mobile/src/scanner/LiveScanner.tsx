// Ш-018: тірі камера. Қаптамадағы бренд жазуына, штрих-кодқа не ҚМДБ QR-кодына бөлек «ұяшық» жабысады,
// статусы ұяшық үстінде тұрады, төменде карточка шығады; қолды түсіргенде соңғы карточка оқуға ыңғайлы сақталып тұрады.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Dimensions, Linking, Pressable, ScrollView, Text, useWindowDimensions, Vibration, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { BarcodeScanningResult, CameraView, useCameraPermissions } from 'expo-camera';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { font } from '../theme/fonts';
import { Key, t } from '../i18n';
import { api, ApiItem, ApiProduct, identifyProduct, Verdict } from '../api/client';
import { careful } from './careful';
import { barcodeCache } from './barcodeCache';
import { Icon, IconName } from '../components/Icon';
import { useTabSpace } from '../components/TabBar';
import { TINTS } from '../theme/tiles';
import { toCardModel } from '../components/cardModel';
import { CameraDenied } from '../states/StateParts';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { chatStore } from '../chat/store';
import { ask, Photo } from '../chat/send';
import { ScanCell, ScanLabel, Viewfinder } from './ScanParts';
import { Found, hasCard, labelFor, ScannerCard } from './ScannerCard';
import { ManualBarcodeModal } from './ManualBarcodeModal';
import HalalOcr, { OcrFrame, OcrMove, OcrProducts } from '../../modules/halal-ocr';
import { BaseItem, loadCompanies, offlineStore, useOffline } from '../offline';
import { BrandIndex, buildBrands, findBrands } from './brands';
import { Box, inside, sameThing } from './boxes';
import { cloudConsent, useCloudConsent } from './cloudConsent';
import { installId } from '../chat/installId';
import type { ScanTone } from './scanTheme';
import { ScanRecord, scanStore } from './scanStore';
import { productAsk, productView } from '../products/model';

type Track = { code: string; x: number; y: number; w: number; h: number; seen: number; read?: number; held?: boolean; centre?: boolean }; // held: ұяшықты телефондағы бақылаушы ұстап тұр

const LOST_MS = 650;        // осынша уақыт көрінбесе, ұяшық өшеді (карточка sticky күйде сақталады)
const WARM_MS = 10_000;     // табтан шыққан соң камера 10 с қана дайын тұрады (жасыл нүкте ұзақ жанбайды)
const MAX_TRACKS = 4;
const LOST_TEXT_MS = 1400;  // жазу баяуырақ оқылады; баяу телефонда бұдан да ұзарады (pace)
const REFIND_MS = 3_500;    // тауар осынша уақыт қайта табылмаса, ұяшығы өшеді
const ASK_MAX = 3;          // серверге бір мезгілде кететін сұрау
const ASK_TRIES = 3;        // атауы көрінбеген тауарды қайта сұрау саны
const REREAD_MS = 12_000;   // бақылауда тұрса да, осы уақыт ішінде бір рет қайта оқылмаса, өшеді
const CONFIRM_MS = 2500;    // бренд осы уақыт ішінде екі кадрда оқылса ғана көрсетіледі

const toneOfItem = (item?: ApiItem): ScanTone => {
  if (!item) return 'missing';
  if (item.kind === 'company' && item.status === 'revoked') return 'haram';
  const m = toCardModel(item);
  return m.tone === 'halal' ? 'halal' : m.tone === 'haram' ? 'haram' : m.tone === 'doubt' ? 'soon' : m.tone === 'warn' ? 'expired' : 'missing';
};

const foundProduct = (p: ApiProduct, subtitle?: string): Found => {
  const v = productView(p);
  const tone: ScanTone = v.kind === 'active' ? 'halal' : v.kind === 'haram' ? 'haram' : v.kind === 'soon' || v.kind === 'doubt' ? 'soon' : 'expired';
  return { product: p, text: v.short, tone, subtitle };
};

const productRecord = (p: ApiProduct): Pick<ScanRecord, 'title' | 'tone'> => {
  const { kind } = productView(p);
  return { title: productAsk(p), tone: p.status === 'pork' ? 'pork' : kind === 'active' ? 'halal' : kind === 'doubt' ? 'check' : kind === 'soon' || kind === 'expired' ? kind : 'missing' };
};

/** Бренд базада бар, бірақ тауарларының бәрі бірдей емес (бірі халал, бірінде шошқа еті көрсетілген): бүкіл брендке «халал» делінбейді. */
const WHY: Partial<Record<Verdict, Key>> = { mixed: 'scan.mixed', pork: 'scan.porkBrand', expired: 'scan.expiredBrand', none: 'scan.noProof', unclear: 'scan.noProof' };
const byBrand = (f: Found, v?: Verdict): Found => {
  const why = v && f.tone !== 'expired' && f.tone !== 'haram' && WHY[v];
  if (!why) return f;
  if (v === 'pork') return { ...f, why, tone: 'haram', label: 'scan.verify' };
  return { ...f, why, tone: v === 'expired' ? 'expired' : 'soon', label: v === 'expired' ? 'scan.expired' : 'scan.verify' };
};

const recordTone = (f: Found): ScanRecord['tone'] =>
  f.tone === 'searching' ? 'missing' : f.tone === 'haram' ? 'pork' : f.why && f.tone === 'soon' ? 'check' : f.tone === 'soon' ? 'soon' : f.tone;

function formatFlags(chk?: { flags?: string[]; has_pork_or_alcohol?: boolean; has_gelatin?: boolean; has_carmine_or_insect?: boolean; has_suspicious_ecodes?: boolean }): string {
  if (!chk) return '';
  const list: string[] = [];
  if (chk.has_pork_or_alcohol) list.push(t('scan.flagPork'));
  if (chk.has_gelatin) list.push(t('scan.flagGelatin'));
  if (chk.has_carmine_or_insect) list.push(t('scan.flagCarmine'));
  if (chk.has_suspicious_ecodes) list.push(t('scan.flagEcode'));
  if (!list.length && chk.flags?.length) list.push(...chk.flags.slice(0, 3));
  return list.join(', ');
}

const NO_FRAMES = 'no camera frames';

export function LiveScanner() {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  const space = useTabSpace();
  const { width } = useWindowDimensions();
  const camRef = useRef<CameraView>(null);
  const [perm, request] = useCameraPermissions();
  const [camera, setCamera] = useState(false); // камера қосулы ма
  const [focused, setFocused] = useState(false);
  const [appActive, setAppActive] = useState(AppState.currentState === 'active');
  const [torch, setTorch] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const [snapping, setSnapping] = useState(false);
  const [toast, setToast] = useState('');
  const [tracks, setTracks] = useState<Track[]>([]);
  const [found, setFound] = useState<Record<string, Found>>({});
  const [sticky, setSticky] = useState<{ code: string; f: Found } | null>(null);
  const offline = useOffline();
  const [preparing, setPreparing] = useState(false);
  const [aliasRev, setAliasRev] = useState(0);
  const brands = useRef<BrandIndex<BaseItem> | null>(null);
  const builtFor = useRef<string | undefined>(undefined); // brands базаның қай нұсқасы мен алиастарынан жасалған
  const maybe = useRef(new Map<string, number>()); // бір рет көрінген, әлі расталмаған брендтер
  const size = useRef({ w: 0, h: 0 });
  const [reader, setReader] = useState<'wait' | 'ok' | 'text' | { problem: string }>('wait');
  const [baseFail, setBaseFail] = useState(false);
  const consent = useCloudConsent();
  const pending = useRef<{ box: Box; at: number }[]>([]);
  const recent = useRef<{ box: Box; found: Found; at: number }[]>([]);
  const asks = useRef(new Map<string, number>());
  const flying = useRef(0);
  const nextId = useRef(1);
  const blind = useRef({ since: 0, triedAt: 0 });
  const textAt = useRef(0);
  const lastHit = useRef(0);
  const lastQr = useRef<{ raw: string; at: number }>({ raw: '', at: 0 });
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const movers = useRef(new Map<string, (x: number, y: number) => void>());
  const pace = useRef(0);
  const view = useRef({ k: 1, fw: 1080, fh: 1440 });
  const live = useRef(new Map<string, Track>());
  const results = useRef(new Map<string, Found>());
  const asked = useRef(false);
  const cool = useRef<ReturnType<typeof setTimeout> | null>(null);
  const painted = useRef(0);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(''), 2600);
  }, []);

  // Қосымша фонға кетсе (Home / экран өшсе), камера мен OCR бірден тоқтайды.
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      const ok = state === 'active';
      setAppActive(ok);
      if (!ok) {
        setTorch(false);
        live.current.clear();
        setTracks([]);
      }
    });
    return () => { sub.remove(); if (toastTimer.current) clearTimeout(toastTimer.current); };
  }, []);

  useFocusEffect(useCallback(() => {
    careful.refresh().then((updated) => { if (updated) setAliasRev((v) => v + 1); });
    barcodeCache.refresh();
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
  // Камера рұқсаты тек сканер беті ашылғанда сұралады.
  useFocusEffect(useCallback(() => {
    if (perm && !perm.granted && perm.canAskAgain && !asked.current) { asked.current = true; request(); }
  }, [perm, request]));

  const pinSticky = useCallback((code: string, f: Found) => {
    if (hasCard(f)) setSticky({ code, f });
  }, []);

  const settle = useCallback((code: string, f: Found) => {
    results.current.set(code, f);
    setFound((v) => ({ ...v, [code]: f }));
    if (hasCard(f)) setSticky({ code, f });
  }, []);

  const lookup = useCallback(async (code: string, opts?: { pin?: boolean }) => {
    const known = results.current.get(code);
    if (known && !known.error) {
      if (opts?.pin) pinSticky(code, known);
      return;
    }
    const put = (f: Found) => {
      results.current.set(code, f);
      setFound((v) => ({ ...v, [code]: f }));
      if (opts?.pin || hasCard(f)) pinSticky(code, f);
    };
    // 1) Алдымен офлайн зерттелген штрих-код кэшінен (0 мс, интернетсіз де істейді).
    const cached = barcodeCache.get(code);
    if (cached) {
      const f = foundProduct(cached, t('scan.offlineHit'));
      put(f);
      scanStore.add({ code, at: Date.now(), ...productRecord(cached) });
      Vibration.vibrate(30);
      return;
    }
    put({ tone: 'searching' });
    if (opts?.pin) showToast(t('scan.checking'));
    try {
      const res = await api.barcode(code);
      if (opts?.pin) setToast('');
      const { candidates, products, product: offProduct, ingredient_check: chk } = res;
      if (products?.[0]) {
        barcodeCache.put(code, products[0]);
        put(foundProduct(products[0]));
        scanStore.add({ code, at: Date.now(), ...productRecord(products[0]) });
        Vibration.vibrate(30);
        return;
      }
      const flags = formatFlags(chk);
      const item = candidates?.[0];
      if (item) {
        let tone = toneOfItem(item);
        let label: Key | undefined;
        let whyText: string | undefined;
        if (chk?.risk === 'haram') {
          tone = 'haram';
          label = 'scan.haram';
          whyText = t('scan.ingHaram', { f: flags || t('scan.flagPork') });
        } else if (chk?.risk === 'doubtful' && tone === 'halal') {
          tone = 'soon';
          label = 'scan.verify';
          whyText = t('scan.ingDoubt', { f: flags || t('scan.flagEcode') });
        }
        const f: Found = { tone, item, label, whyText, subtitle: code };
        put(f);
        scanStore.add({ code, at: Date.now(), title: item.title, tone: recordTone(f) });
        Vibration.vibrate(30);
        return;
      }
      // ҚМДБ базасында жоқ, бірақ OpenFoodFacts өнім мен құрамын (және gemini-decision-2 қаупін) тапса:
      if (offProduct && (offProduct.name || offProduct.brands)) {
        const title = [offProduct.brands, offProduct.name].filter(Boolean).join(' — ');
        let f: Found;
        if (chk?.risk === 'haram') {
          f = { tone: 'haram', label: 'scan.haram', title, whyText: t('scan.ingHaram', { f: flags || t('scan.flagPork') }), subtitle: code, askQuery: title, canSnap: true };
        } else if (chk?.risk === 'doubtful') {
          f = { tone: 'soon', label: 'scan.verify', title, whyText: t('scan.ingDoubt', { f: flags || t('scan.flagEcode') }), subtitle: code, askQuery: title, canSnap: true };
        } else {
          f = { tone: 'missing', title, whyText: chk?.risk === 'clean' ? t('scan.ingClean') : t('scan.notInDb'), subtitle: code, askQuery: title, canSnap: true };
        }
        put(f);
        scanStore.add({ code, at: Date.now(), title, tone: f.tone === 'haram' ? 'pork' : f.tone === 'soon' ? 'check' : 'missing' });
        Vibration.vibrate(30);
        return;
      }
      // Базада мүлде жоқ штрих-код: бейтарап сұр карточка + Чатта сұрау / Құрамын түсіру.
      const f: Found = { tone: 'missing', title: code, why: 'scan.notInDb', askQuery: code, canSnap: true };
      put(f);
      scanStore.add({ code, at: Date.now(), title: code, tone: 'missing' });
      Vibration.vibrate(25);
    } catch {
      if (opts?.pin) setToast('');
      put({ tone: 'missing', title: code, why: 'scan.error', error: true, askQuery: code, canSnap: true });
    }
  }, [pinSticky, showToast]);

  const scanQr = useCallback(async (raw: string) => {
    const now = Date.now();
    if (lastQr.current.raw === raw && now - lastQr.current.at < 4000) return;
    lastQr.current = { raw, at: now };
    if (!/halaldamu\.kz/i.test(raw)) {
      showToast(t('scan.qrNotQmdb'));
      return;
    }
    const key = `qr:${raw}`;
    showToast(t('scan.checking'));
    try {
      const res = await api.qr(raw);
      setToast('');
      if (res.item) {
        const tone = toneOfItem(res.item);
        const f: Found = { tone, item: res.item, isQr: true, subtitle: t('scan.qrFound') };
        settle(key, f);
        scanStore.add({ code: `qr:${res.item.id}`, at: Date.now(), title: res.item.title, tone: recordTone(f) });
        Vibration.vibrate(35);
      } else {
        settle(key, { tone: 'soon', label: 'scan.verify', title: t('scan.qrFound'), why: 'scan.qrMissing', isQr: true, askQuery: raw });
        Vibration.vibrate(25);
      }
    } catch {
      showToast(t('scan.error'));
    }
  }, [settle, showToast]);

  const paint = () => { painted.current = Date.now(); setTracks([...live.current.values()]); };
  const onScan = ({ type: kind, data, bounds }: BarcodeScanningResult) => {
    if (!data) return;
    if (kind === 'qr' || /^https?:\/\//i.test(data) || /halaldamu\.kz/i.test(data)) {
      scanQr(data);
      return;
    }
    if (!/^\d{6,14}$/.test(data)) return;
    if (!bounds?.size) return;
    // Код тауар ұяшығының ішінде болса, бөлек ұяшық салынбайды: нәтижесі сол тауарға беріледі.
    const owner = ownerOf(bounds.origin.x + bounds.size.width / 2, bounds.origin.y + bounds.size.height / 2);
    if (owner) {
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

  // Кадрдан шыққан өнімнің ұяшығын алып тастаймыз (карточка sticky күйде қалады).
  useEffect(() => {
    if (!focused || !appActive) return;
    const timer = setInterval(() => {
      let changed = false;
      live.current.forEach((tr, code) => { if (Date.now() - tr.seen > (!/^\d/.test(code) ? Math.max(LOST_TEXT_MS, tr.held ? 0 : pace.current * 2.5) : LOST_MS)) { forget(code); HalalOcr?.drop(code); changed = true; } });
      if (changed) paint();
    }, 150);
    return () => clearInterval(timer);
  }, [focused, appActive]); // eslint-disable-line react-hooks/exhaustive-deps

  // Бренд базасы + паспорт алиастары телефонда тұрады; жоқ болса, бірінші ашқанда өзі жүктеледі.
  useEffect(() => {
    const stamp = `${offline?.version ?? 'none'}:${aliasRev}`;
    if (!HalalOcr || !focused || (brands.current && builtFor.current === stamp)) return;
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
      brands.current = buildBrands(list, careful.aliases());
      builtFor.current = stamp;
      results.current.forEach((_, code) => { if (code.startsWith('brand:') && !live.current.has(code)) results.current.delete(code); });
    })();
    return () => { gone = true; setPreparing(false); };
  }, [focused, offline?.version, aliasRev]);

  const reading = focused && appActive && !!perm?.granted;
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
      const { seen, match, item, hint, screen } = r;

      // 1) gemini-decision-2 жылдам сүзгісінің сигналдары
      if (hint === 'blurry') {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: 'scan.blurry' });
        if (!last) setTimeout(() => wantCrop(code), 1800);
        return;
      }
      if (hint === 'ingredients_back') {
        if (screen?.has_haram_text) {
          settle(code, { tone: 'haram', label: 'scan.haram', title: t('scan.haram'), why: 'scan.haramText', photoB64: jpeg, askQuery: t('scan.snapPrompt') });
          Vibration.vibrate(40);
        } else {
          settle(code, { tone: 'soon', label: 'scan.backSide', title: t('scan.backSide'), why: 'scan.backSideWhy', photoB64: jpeg, askQuery: t('scan.snapPrompt') });
        }
        return;
      }
      if (item && (match === 'brand' || match === 'maker' || match === 'link')) {
        let res = byBrand({ tone: toneOfItem(item), item, brand: true, photoB64: jpeg }, r.studied?.verdict);
        if (screen?.has_haram_text && res.tone !== 'haram') {
          res = { ...res, tone: 'haram', label: 'scan.haram', why: 'scan.haramText' };
        }
        settle(code, res);
        scanStore.add({ code: `brand:${item.id}`, at: Date.now(), title: item.title, tone: recordTone(res) });
        Vibration.vibrate(30);
      } else if (!seen.is_product) {
        settle(code, { tone: 'searching', hidden: true }); // қол, сөре, еден: ұяшық көрсетілмейді
      } else if (screen?.is_fake_logo) {
        settle(code, { tone: 'haram', label: 'scan.fakeLogo', title: seen.brand || t('scan.fakeLogo'), why: 'scan.fakeLogoWhy', photoB64: jpeg, askQuery: seen.brand || t('scan.snapPrompt') });
        Vibration.vibrate(40);
      } else if (screen?.has_haram_text) {
        settle(code, { tone: 'haram', label: 'scan.haram', title: seen.brand || t('scan.haram'), why: 'scan.haramText', photoB64: jpeg, askQuery: seen.brand || t('scan.snapPrompt') });
        Vibration.vibrate(40);
      } else if (!seen.brand) {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: 'scan.unread' });
        if (!last) setTimeout(() => wantCrop(code), 2500);
      } else if (match === 'guess' || seen.halal_mark === 'qmdb') {
        // Дәлел жеткіліксіз не белгісі бар, бірақ базада жоқ: ешқашан жасыл болмайды.
        settle(code, {
          tone: 'soon', label: 'scan.verify', title: seen.brand,
          why: seen.halal_mark === 'qmdb' ? 'scan.qmdbUnmatched' : 'scan.noProof',
          photoB64: jpeg, askQuery: seen.brand, canSnap: true,
        });
      } else {
        settle(code, { tone: 'missing', title: seen.brand, why: 'scan.missingBrandWhy', photoB64: jpeg, askQuery: seen.brand, canSnap: true });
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

  // Кез келген тауар: екі рет қатар табылса, ұяшық жабысады.
  const onProducts = (p: OcrProducts) => {
    const { vw, vh, k, ox, oy } = fit(p.width, p.height);
    const now = Date.now();
    let fresh = false;
    const seenBoxes: { box: Box; at: number }[] = [];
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

  const fit = (fw: number, fh: number) => {
    const win = Dimensions.get('window');
    const vw = size.current.w || win.width, vh = size.current.h || win.height;
    const k = Math.max(vw / fw, vh / fh);
    view.current = { k, fw, fh };
    return { vw, vh, k, ox: (vw - fw * k) / 2, oy: (vh - fh * k) / 2 };
  };
  const cellX = (cx: number, w: number, vw: number) => (w + 12 < vw ? Math.min(Math.max(cx - w / 2, 6), vw - w - 6) : cx - w / 2);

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
        const sure = hit.exact && hit.line.score >= (f.reader === 'fast' ? 0.6 : 0.8);
        if (live.current.size >= MAX_TRACKS) continue;
        if (!sure && (first === undefined || now - first > Math.max(CONFIRM_MS, pace.current * 2.5))) continue;
      }
      const xs = [0, 2, 4, 6].map((i) => hit.line.corners[i] * k + ox), ys = [1, 3, 5, 7].map((i) => hit.line.corners[i] * k + oy);
      const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      if (cx < 0 || cy < 0 || cx > vw || cy > vh) continue;
      const owner = ownerOf(cx, cy);
      if (owner) {
        if (known) { live.current.delete(code); HalalOcr?.drop(code); fresh = true; }
        if (!results.current.get(owner)?.item && !results.current.get(owner)?.product) {
          const rows = index.rows.get(hit.key)!;
          const item = rows.find((r) => r.status === 'active') ?? rows[0];
          const res = byBrand({ tone: toneOfItem(item), item, brand: true }, careful.of(item.id));
          settle(owner, res);
          scanStore.add({ code: `brand:${item.id}`, at: now, title: item.title, tone: recordTone(res) });
          Vibration.vibrate(30);
        }
        continue;
      }
      const w = Math.max(Math.max(...xs) - Math.min(...xs) + 40, 140), h = Math.max(Math.max(...ys) - Math.min(...ys) + 56, 116);
      const held = !!HalalOcr?.follow(code, f.shot, [(cx - ox) / k / f.width, (cy - oy) / k / f.height, (Math.max(...xs) - Math.min(...xs)) / k / f.width, (Math.max(...ys) - Math.min(...ys)) / k / f.height]);
      const stay = held && known?.held;
      live.current.set(code, { code, w, h, x: stay ? known.x + (known.w - w) / 2 : cellX(cx, w, vw), y: stay ? known.y + (known.h - h) / 2 : cy - h / 2, seen: now, read: now, held });
      fresh = true;
      if (!results.current.has(code)) {
        const rows = index.rows.get(hit.key)!;
        const item = rows.find((r) => r.status === 'active') ?? rows[0];
        const res = byBrand({ tone: toneOfItem(item), item, brand: true }, careful.of(item.id));
        settle(code, res);
        scanStore.add({ code: `brand:${item.id}`, at: now, title: item.title, tone: recordTone(res) });
      }
      if (!known) Vibration.vibrate(30);
    }
    if (fresh) paint();
  };

  const askChat = (q: string, photo?: Photo) => {
    chatStore.newChat();
    router.navigate('/chat');
    ask(q, photo);
  };

  const sendPhotoToChat = (b64: string, prompt?: string) => {
    askChat(prompt || t('scan.snapPrompt'), { uri: `data:image/jpeg;base64,${b64}`, base64: b64, mime: 'image/jpeg' });
  };

  const snapToAi = async (prompt?: string) => {
    if (snapping || !camRef.current) return;
    setSnapping(true);
    try {
      const pic = await camRef.current.takePictureAsync({ base64: true, quality: 0.7 });
      if (pic?.base64) {
        Vibration.vibrate(20);
        askChat(prompt || t('scan.snapPrompt'), { uri: pic.uri, base64: pic.base64, mime: 'image/jpeg' });
      }
    } catch {
      showToast(t('scan.error'));
    } finally {
      setSnapping(false);
    }
  };

  if (!perm) return <View style={{ flex: 1, backgroundColor: '#000' }} />;
  if (!perm.granted) {
    return (
      <View style={{ flex: 1, backgroundColor: '#111111', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
        <CameraDenied onSettings={() => (perm.canAskAgain ? request() : Linking.openSettings())} />
      </View>
    );
  }

  const roundBtn = (icon: IconName, label: string, on: () => void, lit?: boolean) => (
    <Pressable onPress={on} accessibilityRole="button" accessibilityLabel={label}
      style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, backgroundColor: lit ? '#ffffff' : 'rgba(0,0,0,0.48)', alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.75 : 1 })}>
      <Icon name={icon} color={lit ? TINTS.light.amber : '#ffffff'} size={18} />
    </Pressable>
  );

  // Кадрда тұрған карточкалар (бір өнім екі рет шықпауы үшін бірегей кілтпен сүзіледі).
  const codes = tracks.map((x) => x.code);
  const keyOf = (code: string) => {
    const f = found[code];
    if (!hasCard(f)) return undefined;
    return f.product?.id ?? f.item?.id ?? `${f.tone}:${f.title ?? code}`;
  };
  const liveCardCodes = codes.filter((code, i) => keyOf(code) && codes.findIndex((x) => keyOf(x) === keyOf(code)) === i);
  const showSticky = !liveCardCodes.length && !!sticky;
  const displayCards: { code: string; f: Found; isSticky?: boolean }[] = liveCardCodes.length
    ? liveCardCodes.map((code) => ({ code, f: found[code] }))
    : showSticky ? [{ code: sticky.code, f: sticky.f, isSticky: true }] : [];

  // 2+ тауар қатар тұрғанда ұяшық пен карточканы 1, 2, 3 деп нөмірлейміз.
  const numMap = new Map<string, number>();
  if (liveCardCodes.length > 1) liveCardCodes.forEach((code, i) => numMap.set(code, i + 1));

  const hint = toast || (
    !HalalOcr ? t('scan.hint')
      : preparing ? t('scan.base')
        : baseFail ? t('scan.baseFail')
          : typeof reader === 'object' ? `${t('scan.readFail')} (${reader.problem})`
            : t(reader === 'wait' ? 'scan.warm' : reader === 'text' ? 'scan.noBrand' : 'scan.hintText')
  );
  const safeTop = insets.top + 68;

  return (
    <View style={{ flex: 1, backgroundColor: '#000' }}>
      <View pointerEvents="none" style={{ position: 'absolute', inset: 0 }} onLayout={(e) => { size.current = { w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height }; }} />
      {camera && appActive ? (
        <CameraView
          ref={camRef}
          style={{ position: 'absolute', inset: 0 }}
          facing="back"
          enableTorch={torch}
          zoom={zoomed ? 0.25 : 0}
          onBarcodeScanned={focused && appActive ? onScan : undefined}
          barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'upc_e', 'qr'] }}
        />
      ) : null}

      {!tracks.length && !displayCards.length && consent !== 'unknown' ? <Viewfinder /> : null}

      {tracks.map((tr) => {
        const f = found[tr.code];
        if (f?.hidden) return null;
        const n = numMap.get(tr.code);
        const text = labelFor(f);
        return (
          <Frame
            key={tr.code}
            movers={movers.current}
            tr={tr}
            tone={f?.tone ?? 'searching'}
            label={n ? `${n} · ${text}` : text}
            flip={tr.y < safeTop}
          />
        );
      })}

      {/* Жоғарғы панель: сол жақта Тарих, ортада BetaNote (scanner.tsx), оң жақта Шам. */}
      <View style={{ position: 'absolute', left: 14, right: 14, top: insets.top + 8, flexDirection: 'row', justifyContent: 'space-between' }}>
        {roundBtn('history', t('scan.history'), () => scanStore.setView('history'))}
        {roundBtn('bolt', t('scan.torch'), () => setTorch((v) => !v), torch)}
      </View>

      {/* Оң жақ қалқымалы құралдар: 1×/2× зум, қолмен штрих-код енгізу, құрамын ЖИ-ге түсіру. */}
      <View style={{ position: 'absolute', right: 14, top: insets.top + 66, gap: 8, alignItems: 'center' }}>
        <Pressable onPress={() => setZoomed((v) => !v)} accessibilityRole="button" accessibilityLabel={t('scan.zoom')}
          style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, backgroundColor: zoomed ? '#ffffff' : 'rgba(0,0,0,0.48)', alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.75 : 1 })}>
          <Text allowFontScaling={false} style={{ fontFamily: font.bold, fontSize: 12, color: zoomed ? '#111111' : '#ffffff' }}>{zoomed ? '2×' : '1×'}</Text>
        </Pressable>
        {roundBtn('keypad', t('scan.manual'), () => setManualOpen(true))}
        {roundBtn('cam24', t('scan.snapAi'), () => snapToAi())}
      </View>

      <View pointerEvents="box-none" style={{ position: 'absolute', left: 10, right: 10, bottom: space + 8, gap: 8 }}>
        {displayCards.length ? (
          <ScrollView horizontal scrollEnabled={displayCards.length > 2} style={{ flexGrow: 0 }} showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {displayCards.map(({ code, f, isSticky }, idx) => (
              <ScannerCard
                key={code}
                f={f}
                narrow={displayCards.length > 1}
                width={displayCards.length === 1 ? width - 20 : displayCards.length === 2 ? (width - 28) / 2 : (width - 28) / 2.25}
                num={displayCards.length > 1 ? idx + 1 : undefined}
                onAsk={(q) => askChat(q)}
                onCheckPhoto={f.photoB64 ? () => sendPhotoToChat(f.photoB64!, f.askQuery) : f.canSnap ? () => snapToAi(f.askQuery) : undefined}
                onDismiss={isSticky ? () => setSticky(null) : undefined}
              />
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

        {(toast || (!displayCards.length && !tracks.length)) ? (
          <View pointerEvents="none" style={{ alignItems: 'center' }}>
            <View style={{ paddingVertical: 6, paddingHorizontal: 14, borderRadius: 999, backgroundColor: 'rgba(0,0,0,0.58)', maxWidth: width - 32 }}>
              <Text numberOfLines={2} style={{ ...type.labelStrong, textAlign: 'center', color: '#ffffff' }}>{hint}</Text>
            </View>
          </View>
        ) : null}
      </View>

      <ManualBarcodeModal
        open={manualOpen}
        onClose={() => setManualOpen(false)}
        onSubmit={(code) => lookup(code, { pin: true })}
      />
    </View>
  );
}

// Ұяшық өніммен бірге жылжиды; қозғалысы жұмсартылған.
function Frame({ tr, tone, label, flip, movers }: { movers: Map<string, (x: number, y: number) => void>; tr: Track; tone: ScanTone; label: string; flip: boolean }) {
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
      <ScanLabel frame={rect} tone={tone} text={label} flip={flip} />
    </Animated.View>
  );
}
