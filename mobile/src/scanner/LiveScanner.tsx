// Ш-018 / Ш-060: тірі камера. Google ML Kit STREAM_MODE (дайын C++ trackingId) + 60–120 FPS натив Canvas оверлейі
// (ScannerOverlayView): координаттар JS көпірінен өтпей тікелей нативте майдай тегіс салынады.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Dimensions, Linking, Pressable, ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { BarcodeScanningResult, CameraView, useCameraPermissions } from 'expo-camera';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { haptic } from '../theme/haptics';
import { type } from '../theme/type';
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
import HalalOcr, { OcrFrame, OcrProducts, OverlayMeta, ScannerOverlay } from '../../modules/halal-ocr';
import { BaseItem, loadCompanies, offlineStore, useOffline } from '../offline';
import { BrandIndex, buildBrands, findBrands } from './brands';
import { Box, inside, sameThing } from './boxes';
import { cloudConsent, useCloudConsent } from './cloudConsent';
import { installId } from '../chat/installId';
import type { ScanTone } from './scanTheme';
import { ScanRecord, scanStore } from './scanStore';
import { productAsk, productView } from '../products/model';
import { ProductDetailModal } from '../places/detail/OrgTabsContent';
import { PhotoViewer } from '../components/PhotoViewer';
import { placePageStore } from '../places/placePageStore';
import { prefsStore } from '../prefs';

type Track = { code: string; x: number; y: number; w: number; h: number; seen: number };

const LOST_BC_MS = 700;     // штрих-код кадрдан кеткен соң ұяшық өшеді (карточка sticky күйде қалады)
const LOST_STREAM_MS = 900; // ML Kit STREAM_MODE тауары кадрдан кетсе
const LOST_TEXT_MS = 1400;  // жеке OCR бренд жазуы
const LOST_CENTRE_MS = 3500;
const WARM_MS = 10_000;     // табтан шыққан соң камера 10 с қана дайын тұрады (жасыл нүкте ұзақ жанбайды)
const MAX_TRACKS = 4;
const ASK_MAX = 3;          // серверге бір мезгілде кететін сұрау
const ASK_TRIES = 3;        // атауы көрінбеген тауарды қайта сұрау саны
const CONFIRM_MS = 2500;    // бренд осы уақыт ішінде екі кадрда оқылса ғана көрсетіледі

const isProductTrack = (code: string) => code.startsWith('m:') || code.startsWith('c:');

const toneOfItem = (item?: ApiItem): ScanTone => {
  if (!item) return 'missing';
  if (item.kind === 'company' && item.status === 'revoked') return 'haram';
  const m = toCardModel(item);
  return m.tone === 'halal' ? 'halal' : m.tone === 'haram' ? 'haram' : m.tone === 'doubt' ? 'soon' : m.tone === 'warn' ? 'expired' : 'missing';
};

const foundProduct = (p: ApiProduct, subtitle?: string): Found => {
  const v = productView(p);
  const tone: ScanTone = v.kind === 'active' || v.kind === 'allowed' ? 'halal' : v.kind === 'haram' ? 'haram' : v.kind === 'soon' || v.kind === 'doubt' ? 'soon' : 'expired';
  return { product: p, text: v.short, tone, subtitle };
};

const productRecord = (p: ApiProduct): Pick<ScanRecord, 'title' | 'tone'> => {
  const { kind } = productView(p);
  return { title: productAsk(p), tone: p.status === 'pork' ? 'pork' : kind === 'active' || kind === 'allowed' ? 'halal' : kind === 'doubt' ? 'check' : kind === 'soon' || kind === 'expired' ? kind : 'missing' };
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
  const [camera, setCamera] = useState(false);
  const [focused, setFocused] = useState(false);
  const [appActive, setAppActive] = useState(AppState.currentState === 'active');
  const [torch, setTorch] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const [snapping, setSnapping] = useState(false);
  const [toast, setToast] = useState('');
  const [tracks, setTracks] = useState<Track[]>([]);
  const [found, setFound] = useState<Record<string, Found>>({});
  const [sticky, setSticky] = useState<{ code: string; f: Found } | null>(null);
  const [pickedProduct, setPickedProduct] = useState<ApiProduct | null>(null);
  const [zoomUri, setZoomUri] = useState<string | null>(null);
  const offline = useOffline();
  const [preparing, setPreparing] = useState(false);
  const [aliasRev, setAliasRev] = useState(0);
  const brands = useRef<BrandIndex<BaseItem> | null>(null);
  const builtFor = useRef<string | undefined>(undefined);
  const maybe = useRef(new Map<string, number>());
  const seenHits = useRef(new Map<string, number>()); // ML Kit trackingId-ні 2 кадрда растау
  const suppressedBc = useRef(new Set<string>());     // "m:" тауар ішіне байланған штрих-кодтар (нативте қос ұяшық шықпасын)
  const size = useRef({ w: 0, h: 0 });
  const [reader, setReader] = useState<'wait' | 'ok' | 'text' | { problem: string }>('wait');
  const [baseFail, setBaseFail] = useState(false);
  const consent = useCloudConsent();
  const recent = useRef<{ box: Box; found: Found; at: number }[]>([]);
  const asks = useRef(new Map<string, number>());
  const flying = useRef(0);
  const nextCentre = useRef(1);
  const blind = useRef({ since: 0, triedAt: 0 });
  const textAt = useRef(0);
  const lastHit = useRef(0);
  const lastQr = useRef<{ raw: string; at: number }>({ raw: '', at: 0 });
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pace = useRef(0);
  const live = useRef(new Map<string, Track>());
  const results = useRef(new Map<string, Found>());
  const asked = useRef(false);
  const cool = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastMetaSig = useRef('');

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
        seenHits.current.clear();
        suppressedBc.current.clear();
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
      seenHits.current.clear();
      suppressedBc.current.clear();
      setTracks([]);
      cool.current = setTimeout(() => setCamera(false), WARM_MS);
    };
  }, []));
  useEffect(() => () => { if (cool.current) clearTimeout(cool.current); }, []);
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

  const lookup = useCallback(async (rawCode: string, opts?: { pin?: boolean }) => {
    const key = `bc:${rawCode}`;
    const known = results.current.get(key);
    if (known && !known.error) {
      if (opts?.pin) pinSticky(key, known);
      return;
    }
    const put = (f: Found) => {
      results.current.set(key, f);
      setFound((v) => ({ ...v, [key]: f }));
      if (opts?.pin || hasCard(f)) pinSticky(key, f);
    };
    // 1) Алдымен офлайн зерттелген штрих-код кэшінен (0 мс, интернетсіз де істейді).
    const cached = barcodeCache.get(rawCode);
    if (cached) {
      const f = foundProduct(cached, t('scan.offlineHit'));
      put(f);
      scanStore.add({ code: rawCode, at: Date.now(), ...productRecord(cached) });
      haptic.forScanTone(f.tone);
      return;
    }
    put({ tone: 'searching' });
    if (opts?.pin) showToast(t('scan.checking'));
    try {
      const res = await api.barcode(rawCode);
      if (opts?.pin) setToast('');
      const { candidates, products, product: offProduct, ingredient_check: chk } = res;
      if (products?.[0]) {
        barcodeCache.put(rawCode, products[0]);
        const fp = foundProduct(products[0]);
        put(fp);
        scanStore.add({ code: rawCode, at: Date.now(), ...productRecord(products[0]) });
        haptic.forScanTone(fp.tone);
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
        const f: Found = { tone, item, label, whyText, subtitle: rawCode };
        put(f);
        scanStore.add({ code: rawCode, at: Date.now(), title: item.title, tone: recordTone(f) });
        haptic.forScanTone(tone);
        return;
      }
      if (offProduct && (offProduct.name || offProduct.brands)) {
        const title = [offProduct.brands, offProduct.name].filter(Boolean).join(' — ');
        let f: Found;
        if (chk?.risk === 'haram') {
          f = { tone: 'haram', label: 'scan.haram', title, whyText: t('scan.ingHaram', { f: flags || t('scan.flagPork') }), subtitle: rawCode, askQuery: title, canSnap: true };
        } else if (chk?.risk === 'doubtful') {
          f = { tone: 'soon', label: 'scan.verify', title, whyText: t('scan.ingDoubt', { f: flags || t('scan.flagEcode') }), subtitle: rawCode, askQuery: title, canSnap: true };
        } else {
          f = { tone: 'missing', title, whyText: chk?.risk === 'clean' ? t('scan.ingClean') : t('scan.notInDb'), subtitle: rawCode, askQuery: title, canSnap: true };
        }
        put(f);
        scanStore.add({ code: rawCode, at: Date.now(), title, tone: f.tone === 'haram' ? 'pork' : f.tone === 'soon' ? 'check' : 'missing' });
        haptic.forScanTone(f.tone);
        return;
      }
      const f: Found = { tone: 'missing', title: rawCode, why: 'scan.notInDb', askQuery: rawCode, canSnap: true };
      put(f);
      scanStore.add({ code: rawCode, at: Date.now(), title: rawCode, tone: 'missing' });
      haptic.warning();
    } catch {
      if (opts?.pin) setToast('');
      haptic.error();
      put({ tone: 'missing', title: rawCode, why: 'scan.error', error: true, askQuery: rawCode, canSnap: true });
    }
  }, [pinSticky, showToast]);

  const scanQr = useCallback(async (raw: string) => {
    const now = Date.now();
    if (lastQr.current.raw === raw && now - lastQr.current.at < 4000) return;
    lastQr.current = { raw, at: now };
    if (!/halaldamu\.kz/i.test(raw)) {
      haptic.warning();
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
        haptic.forScanTone(tone);
      } else {
        settle(key, { tone: 'soon', label: 'scan.verify', title: t('scan.qrFound'), why: 'scan.qrMissing', isQr: true, askQuery: raw });
        haptic.warning();
      }
    } catch {
      haptic.error();
      showToast(t('scan.error'));
    }
  }, [settle, showToast]);

  const syncTracks = () => setTracks([...live.current.values()]);

  const ownerOf = (x: number, y: number) => {
    for (const [code, tr] of live.current) if (isProductTrack(code) && inside(tr, x, y)) return code;
    return null;
  };

  const forget = (code: string) => {
    const tr = live.current.get(code), f = results.current.get(code);
    if (tr && f && isProductTrack(code) && f.tone !== 'searching') {
      recent.current = [...recent.current.slice(-5), { box: { ...tr }, found: f, at: Date.now() }];
    }
    if (isProductTrack(code)) {
      results.current.delete(code);
      asks.current.delete(code);
      seenHits.current.delete(code);
    }
    suppressedBc.current.delete(code);
    return live.current.delete(code);
  };

  const onScan = ({ type: kind, data, bounds }: BarcodeScanningResult) => {
    if (!data) return;
    if (kind === 'qr' || /^https?:\/\//i.test(data) || /halaldamu\.kz/i.test(data)) {
      scanQr(data);
      return;
    }
    if (!/^\d{6,14}$/.test(data) || !bounds?.size) return;
    const key = `bc:${data}`;
    const cx = bounds.origin.x + bounds.size.width / 2;
    const cy = bounds.origin.y + bounds.size.height / 2;
    const owner = ownerOf(cx, cy);
    if (owner) {
      suppressedBc.current.add(key);
      HalalOcr?.syncMeta([{ id: key, tone: 'searching', label: '', hidden: true }]);
      const give = () => {
        const r = results.current.get(key), now = results.current.get(owner);
        if ((r?.product && now?.product !== r.product) || (r?.item && !now?.item && !now?.product)) settle(owner, r);
      };
      if (results.current.has(key)) give(); else lookup(data).then(give);
      return;
    }
    suppressedBc.current.delete(key);
    const known = live.current.get(key);
    if (!known && live.current.size >= MAX_TRACKS) return;
    const w = Math.max(bounds.size.width + 36, 140), h = Math.max(bounds.size.height + 64, 124);
    live.current.set(key, { code: key, w, h, x: cx - w / 2, y: cy - h / 2, seen: Date.now() });
    if (!known) { lookup(data); syncTracks(); }
    else if (!ScannerOverlay) syncTracks();
  };

  // Кадрдан шыққан тауарларды тазарту (натив оверлей өзі плавно сөндіреді).
  useEffect(() => {
    if (!focused || !appActive) return;
    const timer = setInterval(() => {
      const now = Date.now();
      let changed = false;
      live.current.forEach((tr, code) => {
        const ttl = code.startsWith('bc:') ? LOST_BC_MS
          : code.startsWith('m:') ? LOST_STREAM_MS
            : code.startsWith('c:') ? LOST_CENTRE_MS
              : Math.max(LOST_TEXT_MS, pace.current * 2.5);
        if (now - tr.seen > ttl) {
          forget(code);
          HalalOcr?.drop(code);
          changed = true;
        }
      });
      if (changed) syncTracks();
    }, 180);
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
    lastMetaSig.current = '';
    const sub = HalalOcr.addListener('onText', (f) => { clearTimeout(silent); onText(f); });
    const prod = HalalOcr.addListener('onProducts', (p) => { clearTimeout(silent); setReader((v) => (v === 'wait' || (typeof v === 'object' && v.problem === NO_FRAMES) ? 'ok' : v)); onProducts(p); });
    const crop = HalalOcr.addListener('onCrop', (x) => { askServer(x.id, x.jpeg); });
    const bad = HalalOcr.addListener('onProblem', (p) => { clearTimeout(silent); setReader({ problem: `${p.stage}: ${p.message}` }); });
    const silent = setTimeout(() => setReader({ problem: NO_FRAMES }), 12_000);
    HalalOcr.start();
    return () => {
      clearTimeout(silent);
      sub.remove(); prod.remove(); crop.remove(); bad.remove();
      asks.current.clear(); maybe.current.clear(); seenHits.current.clear();
      HalalOcr!.stop();
    };
  }, [reading]); // eslint-disable-line react-hooks/exhaustive-deps

  // Серверден тану: бір тауарға бір рет, қол тынышталғанда. Келісімсіз ешқашан жіберілмейді.
  const wantCrop = (code: string) => {
    const tr = live.current.get(code), f = results.current.get(code);
    if (!tr || cloudConsent.get() !== 'yes' || (f && (f.tone !== 'searching' || f.hidden))) return;
    if ((asks.current.get(code) ?? 0) >= ASK_TRIES) return;
    if (flying.current >= ASK_MAX) { setTimeout(() => wantCrop(code), 600); return; }
    HalalOcr?.crop(code);
  };

  const askServer = async (code: string, jpeg: string) => {
    const f = results.current.get(code);
    if (!live.current.has(code) || (f && f.tone !== 'searching') || cloudConsent.get() !== 'yes') return;
    asks.current.set(code, (asks.current.get(code) ?? 0) + 1);
    flying.current++;
    try {
      const r = await identifyProduct(jpeg, await installId(), prefsStore.get().city || '');
      const had = results.current.get(code);
      if (!live.current.has(code) || had?.item || had?.product) return;
      const { seen, match, item, product: visProduct, alternatives, hint, screen } = r;

      if (hint === 'blurry') {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: 'scan.blurry' });
        if (!last) setTimeout(() => wantCrop(code), 1800);
        return;
      }
      const hasPorkOrAlc = Boolean(screen?.has_pork_or_alcohol ?? screen?.has_haram_text);
      const hasDoubtfulAdd = Boolean(!hasPorkOrAlc && screen?.has_doubtful_additive);

      if (hint === 'ingredients_back') {
        if (hasPorkOrAlc) {
          settle(code, { tone: 'haram', label: 'scan.haram', title: t('scan.haram'), why: 'scan.haramText', photoB64: jpeg, askQuery: t('scan.snapPrompt'), alternatives });
          haptic.error();
        } else if (hasDoubtfulAdd) {
          settle(code, { tone: 'soon', label: 'scan.doubtfulAdd', title: t('scan.doubtfulAdd'), why: 'scan.doubtfulAddWhy', photoB64: jpeg, askQuery: t('scan.snapPrompt'), alternatives });
          haptic.warning();
        } else {
          settle(code, { tone: 'soon', label: 'scan.backSide', title: t('scan.backSide'), why: 'scan.backSideWhy', photoB64: jpeg, askQuery: t('scan.snapPrompt') });
        }
        return;
      }
      if (visProduct) {
        let res: Found = { ...foundProduct(visProduct), photoB64: jpeg, alternatives };
        if (hasPorkOrAlc && res.tone !== 'haram') {
          res = { ...res, tone: 'haram', label: 'scan.haram', why: 'scan.haramText' };
        }
        settle(code, res);
        scanStore.add({ code: `prod:${visProduct.id}`, at: Date.now(), ...productRecord(visProduct) });
        haptic.forScanTone(res.tone);
      } else if (item && (match === 'brand' || match === 'maker' || match === 'link' || match === 'visual')) {
        let res = byBrand({ tone: toneOfItem(item), item, brand: true, photoB64: jpeg, alternatives }, r.studied?.verdict);
        if (hasPorkOrAlc && res.tone !== 'haram') {
          res = { ...res, tone: 'haram', label: 'scan.haram', why: 'scan.haramText' };
        }
        settle(code, res);
        scanStore.add({ code: `brand:${item.id}`, at: Date.now(), title: item.title, tone: recordTone(res) });
        haptic.forScanTone(res.tone);
      } else if (!seen.is_product) {
        settle(code, { tone: 'searching', hidden: true });
      } else if (screen?.is_fake_logo) {
        settle(code, { tone: 'haram', label: 'scan.fakeLogo', title: seen.brand || t('scan.fakeLogo'), why: 'scan.fakeLogoWhy', photoB64: jpeg, askQuery: seen.brand || t('scan.snapPrompt'), alternatives });
        haptic.error();
      } else if (hasPorkOrAlc) {
        settle(code, { tone: 'haram', label: 'scan.haram', title: seen.brand || t('scan.haram'), why: 'scan.haramText', photoB64: jpeg, askQuery: seen.brand || t('scan.snapPrompt'), alternatives });
        haptic.error();
      } else if (hasDoubtfulAdd) {
        settle(code, { tone: 'soon', label: 'scan.doubtfulAdd', title: seen.brand || t('scan.doubtfulAdd'), why: 'scan.doubtfulAddWhy', photoB64: jpeg, askQuery: seen.brand || t('scan.snapPrompt'), canSnap: true, alternatives });
        haptic.warning();
      } else if (!seen.brand) {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: 'scan.unread' });
        if (!last) setTimeout(() => wantCrop(code), 2500);
      } else if (match === 'guess' || seen.halal_mark === 'qmdb') {
        settle(code, {
          tone: 'soon', label: 'scan.verify', title: seen.brand,
          why: seen.halal_mark === 'qmdb' ? 'scan.qmdbUnmatched' : 'scan.noProof',
          photoB64: jpeg, askQuery: seen.brand, canSnap: true, alternatives,
        });
        if (seen.halal_mark === 'qmdb') haptic.warning();
      } else {
        settle(code, { tone: 'missing', title: seen.brand, why: 'scan.missingBrandWhy', photoB64: jpeg, askQuery: seen.brand, canSnap: true, alternatives });
        scanStore.add({ code: `brand:${seen.brand}`, at: Date.now(), title: seen.brand, tone: 'missing' });
        haptic.warning();
      }
    } catch {
      if (live.current.has(code) && !results.current.get(code)?.item && !results.current.get(code)?.product) {
        const last = (asks.current.get(code) ?? 0) >= ASK_TRIES;
        settle(code, { tone: 'searching', label: last ? 'scan.error' : 'scan.checking' });
        if (!last) setTimeout(() => wantCrop(code), 2000);
      }
    } finally { flying.current--; }
  };
  useEffect(() => { if (consent === 'yes') live.current.forEach((_, code) => { if (isProductTrack(code)) wantCrop(code); }); }, [consent]); // eslint-disable-line react-hooks/exhaustive-deps

  const fit = (fw: number, fh: number) => {
    const win = Dimensions.get('window');
    const vw = size.current.w || win.width, vh = size.current.h || win.height;
    const k = Math.max(vw / fw, vh / fh);
    return { vw, vh, k, ox: (vw - fw * k) / 2, oy: (vh - fh * k) / 2 };
  };

  // Google ML Kit STREAM_MODE: дайын trackingId ("m:...") келеді, 60–120 FPS сызу нативте жүреді.
  const onProducts = (p: OcrProducts) => {
    const { vw, vh, k, ox, oy } = fit(p.width, p.height);
    const now = Date.now();
    let listChanged = false;
    const items = p.items;

    // Тауар бүкіл экранды толтырып, ML Kit шекарасын көрмесе — ортасынан жақын ұяшық ашамыз.
    if (items.length || live.current.size) blind.current.since = 0;
    else if (!blind.current.since) blind.current.since = now;
    else if (now - blind.current.since > 900 && now - textAt.current < 2500 && now - blind.current.triedAt > 8000) {
      blind.current.triedAt = now;
      const code = `c:${nextCentre.current++}`;
      const box: Box = { x: vw * 0.12, y: vh * 0.16, w: vw * 0.76, h: vh * 0.5 };
      HalalOcr?.setBox(code, (box.x - ox) / k / p.width, (box.y - oy) / k / p.height, (box.x + box.w - ox) / k / p.width, (box.y + box.h - oy) / k / p.height, p.width, p.height, LOST_CENTRE_MS);
      live.current.set(code, { code, ...box, seen: now });
      settle(code, { tone: 'searching', label: 'scan.checking' });
      wantCrop(code);
      listChanged = true;
    }

    for (const it of items) {
      const box: Box = {
        x: it.l * p.width * k + ox,
        y: it.t * p.height * k + oy,
        w: (it.r - it.l) * p.width * k,
        h: (it.b - it.t) * p.height * k,
      };
      const existing = live.current.get(it.id);
      if (existing) {
        existing.x = box.x; existing.y = box.y; existing.w = box.w; existing.h = box.h;
        existing.seen = now;
        continue;
      }
      // ML Kit STREAM_MODE C++ трекері trackingId-ні ішкі сүзгіден өткізіп береді — артық 2-кадр кідірісінсіз лезде жабысады!
      if (live.current.size >= MAX_TRACKS) continue;
      live.current.set(it.id, { code: it.id, ...box, seen: now });
      const old = recent.current.find((q) => now - q.at < 2500 && sameThing(q.box, box));
      settle(it.id, old ? old.found : { tone: 'searching', label: 'scan.checking' });
      if (!old) wantCrop(it.id);
      listChanged = true;
    }

    if (listChanged) syncTracks();
  };

  const onText = (f: OcrFrame) => {
    const index = brands.current;
    const { vw, vh, k, ox, oy } = fit(f.width, f.height);
    const now = Date.now();
    if (f.reader === 'deep') pace.current = f.ms;
    if (!index) { setReader('ok'); return; }
    let listChanged = false;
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
        if (known) { live.current.delete(code); HalalOcr?.drop(code); listChanged = true; }
        if (!results.current.get(owner)?.item && !results.current.get(owner)?.product) {
          const rows = index.rows.get(hit.key)!;
          const item = rows.find((r) => r.status === 'active') ?? rows[0];
          const res = byBrand({ tone: toneOfItem(item), item, brand: true }, careful.of(item.id));
          settle(owner, res);
          scanStore.add({ code: `brand:${item.id}`, at: now, title: item.title, tone: recordTone(res) });
          haptic.forScanTone(res.tone);
        }
        continue;
      }
      // Жеке бренд жазуы (ML Kit шекарасынан тыс): натив 60 FPS оверлейде сызылады.
      const rxs = [0, 2, 4, 6].map((i) => hit.line.corners[i]), rys = [1, 3, 5, 7].map((i) => hit.line.corners[i]);
      const bw = Math.max(Math.max(...rxs) - Math.min(...rxs), f.width * 0.2);
      const bh = Math.max(Math.max(...rys) - Math.min(...rys), f.height * 0.1);
      const rcx = (Math.min(...rxs) + Math.max(...rxs)) / 2, rcy = (Math.min(...rys) + Math.max(...rys)) / 2;
      const nl = (rcx - bw * 0.72) / f.width, nt = (rcy - bh * 1.15) / f.height;
      const nr = (rcx + bw * 0.72) / f.width, nb = (rcy + bh * 1.15) / f.height;
      HalalOcr?.setBox(code, nl, nt, nr, nb, f.width, f.height, LOST_TEXT_MS);
      const w = Math.max(Math.max(...xs) - Math.min(...xs) + 40, 140), h = Math.max(Math.max(...ys) - Math.min(...ys) + 56, 116);
      live.current.set(code, { code, w, h, x: cx - w / 2, y: cy - h / 2, seen: now });
      if (!known) listChanged = true;
      if (!results.current.has(code)) {
        const rows = index.rows.get(hit.key)!;
        const item = rows.find((r) => r.status === 'active') ?? rows[0];
        const res = byBrand({ tone: toneOfItem(item), item, brand: true }, careful.of(item.id));
        settle(code, res);
        scanStore.add({ code: `brand:${item.id}`, at: now, title: item.title, tone: recordTone(res) });
        if (!known) haptic.forScanTone(res.tone);
      } else if (!known) {
        haptic.forScanTone(results.current.get(code)?.tone ?? 'halal');
      }
    }
    if (listChanged) syncTracks();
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
        haptic.soft();
        askChat(prompt || t('scan.snapPrompt'), { uri: pic.uri, base64: pic.base64, mime: 'image/jpeg' });
      }
    } catch {
      haptic.error();
      showToast(t('scan.error'));
    } finally {
      setSnapping(false);
    }
  };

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

  const numMap = new Map<string, number>();
  if (liveCardCodes.length > 1) liveCardCodes.forEach((code, i) => numMap.set(code, i + 1));

  // Натив 60 FPS оверлейге тек статус/мәтін өзгергенде ғана синхрондалады (координатқа тимейді!).
  useEffect(() => {
    if (!HalalOcr || !reading) return;
    const items: OverlayMeta[] = tracks.map((tr) => {
      const f = found[tr.code];
      const n = numMap.get(tr.code);
      const text = labelFor(f);
      return {
        id: tr.code,
        tone: f?.tone ?? 'searching',
        label: n ? `${n} · ${text}` : text,
        hidden: !!f?.hidden || suppressedBc.current.has(tr.code),
      };
    });
    const sig = JSON.stringify(items);
    if (sig === lastMetaSig.current) return;
    lastMetaSig.current = sig;
    if (items.length) HalalOcr.syncMeta(items);
  }, [tracks, found, reading]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!perm) return <View style={{ flex: 1, backgroundColor: '#000' }} />;
  if (!perm.granted) {
    return (
      <View style={{ flex: 1, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center', padding: 16 }}>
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

      {/* 60–120 FPS натив Android Canvas оверлейі; модуль жоқ платформада (iOS/веб) резервтік SVG ұяшық. */}
      {ScannerOverlay ? (
        <ScannerOverlay pointerEvents="none" safeTop={safeTop} style={{ position: 'absolute', inset: 0 }} />
      ) : (
        tracks.map((tr) => {
          const f = found[tr.code];
          if (f?.hidden) return null;
          const n = numMap.get(tr.code);
          const text = labelFor(f);
          const rect = { x: Math.round(tr.x), y: Math.round(tr.y), w: Math.round(tr.w), h: Math.round(tr.h) };
          return (
            <React.Fragment key={tr.code}>
              <ScanCell frame={rect} tone={f?.tone ?? 'searching'} />
              <ScanLabel frame={rect} tone={f?.tone ?? 'searching'} text={n ? `${n} · ${text}` : text} flip={tr.y < safeTop} />
            </React.Fragment>
          );
        })
      )}

      {/* Жоғарғы панель: сол жақта Тарих, ортада BetaNote (scanner.tsx), оң жақта Шам. */}
      <View style={{ position: 'absolute', left: 14, right: 14, top: insets.top + 8, flexDirection: 'row', justifyContent: 'space-between' }}>
        {roundBtn('history', t('scan.history'), () => scanStore.setView('history'))}
        {roundBtn('bolt', t('scan.torch'), () => { haptic.tick(); setTorch((v) => !v); }, torch)}
      </View>

      {/* Оң жақ қалқымалы құралдар: 1×/2× зум, құрамын ЖИ-ге түсіру. */}
      <View style={{ position: 'absolute', right: 14, top: insets.top + 66, gap: 8, alignItems: 'center' }}>
        <Pressable onPress={() => { haptic.tick(); setZoomed((v) => !v); }} accessibilityRole="button" accessibilityLabel={t('scan.zoom')}
          style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, backgroundColor: zoomed ? c.brandPrimary : 'rgba(0,0,0,0.48)', alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.75 : 1 })}>
          <Text allowFontScaling={false} style={{ ...type.labelStrong, color: zoomed ? c.textOnBrand : '#ffffff' }}>{zoomed ? '2×' : '1×'}</Text>
        </Pressable>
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
                onSelectProduct={(p) => setPickedProduct(p)}
                onOpenOrg={(orgId, orgTitle) => {
                  placePageStore.open({ id: orgId, title: orgTitle, subtitle: '', cert: '', tone: 'halal', badge: '' });
                  router.push({ pathname: '/place', params: { id: orgId } });
                }}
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

      <ProductDetailModal
        product={pickedProduct}
        variant={pickedProduct?.status === 'restaurant' ? 'place' : 'manufacturer'}
        city={prefsStore.get().city || ''}
        onClose={() => setPickedProduct(null)}
        onZoomPhoto={(uri) => { setPickedProduct(null); setZoomUri(uri); }}
        onOpenOrg={(orgKey, orgTitle) => {
          placePageStore.open({ id: orgKey, title: orgTitle, subtitle: '', cert: '', tone: 'halal', badge: '' });
          router.push({ pathname: '/place', params: { id: orgKey } });
        }}
        onSelectProduct={(p) => setPickedProduct(p)}
        onAskAi={(q) => askChat(q)}
      />
      <PhotoViewer uri={zoomUri} onClose={() => setZoomUri(null)} />
    </View>
  );
}
