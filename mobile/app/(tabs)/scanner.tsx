import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Linking, Platform, Pressable, Text, View } from 'react-native';
import { router } from 'expo-router';
import { CameraDenied } from '../../src/states/StateParts';
import { permStore } from '../../src/scanner/permStore';
import { goBack } from '../../src/profile/ProfileParts';
import { Icon } from '../../src/components/Icon';
import { useTopInset } from '../../src/theme/useTopInset';
import Svg, { Rect, Path } from 'react-native-svg';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useTheme } from '../../src/theme/useTheme';
import { font } from '../../src/theme/fonts';
import { scanColors, ph as phColors } from '../../src/scanner/scanTheme';
import { ScanCards, ScanCell, ScanItem, ScanLabel, ScanCardData, Rect4 } from '../../src/scanner/ScanParts';
import { demoStates, DemoState } from '../../src/scanner/demoStates';
import { api } from '../../src/api/client';
import { daysLeft } from '../../src/components/cardModel';
import { t } from '../../src/i18n';

function demoNumber(): number | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const d = new URLSearchParams(window.location.search).get('demo');
  const m = d && /^scan-(\d)$/.exec(d);
  return m ? Number(m[1]) : null;
}

// Веб/салыстыру үшін «сөре» фоны мен өнім плейсхолдерлері (нақты қолданбада орнына камера).
function DemoBackdrop({ st }: { st: DemoState }) {
  const { scheme } = useTheme();
  const sc = scanColors[scheme];
  return (
    <View style={{ position: 'absolute', inset: 0, backgroundColor: sc.camBg }}>
      <View style={{ position: 'absolute', left: 0, right: 0, top: 330, height: 10, backgroundColor: sc.shelf }} />
      <View style={{ position: 'absolute', left: 0, right: 0, top: 520, height: 10, backgroundColor: sc.shelf }} />
      {st.ghost ? (
        <View style={{ position: 'absolute', left: 40, top: 130, width: 300, height: 300, borderRadius: 22, borderWidth: 2, borderColor: '#ffffff', borderStyle: 'dashed', opacity: 0.5 }} />
      ) : null}
      {st.ph.map((p, i) => <Placeholder key={i} r={p.r} color={phColors[scheme][p.ci]} qr={p.qr} />)}
    </View>
  );
}

function Placeholder({ r, color, qr }: { r: Rect4; color: string; qr?: boolean }) {
  const { scheme } = useTheme();
  const sc = scanColors[scheme];
  if (qr) {
    return (
      <View style={{ position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: 16, backgroundColor: sc.qrBg, alignItems: 'center', justifyContent: 'center' }}>
        <Svg width={70} height={70} viewBox="0 0 70 70" fill="none">
          {[[8.75, 8.75], [46.67, 8.75], [8.75, 46.67]].map(([x, y], i) => (
            <Rect key={i} x={x} y={y} width={14.58} height={14.58} rx={2.9} stroke={sc.qrLine} strokeWidth={4.0833} strokeLinecap="round" />
          ))}
          <Path d="M61.25 46.668H52.5C50.95 46.668 49.47 47.28 48.38 48.38C47.28 49.47 46.67 50.95 46.67 52.5V61.25M35 20.418V29.168C35 30.715 34.385 32.199 33.29 33.293C32.2 34.387 30.714 35 29.167 35H20.417M46.667 35H49.583M35 61.249V58.332" stroke={sc.qrLine} strokeWidth={4.0833} strokeLinecap="round" strokeLinejoin="round" />
        </Svg>
      </View>
    );
  }
  const bw = r.w * 0.8, bh = r.h * 0.32;
  return (
    <View style={{ position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: 12, backgroundColor: color, overflow: 'hidden' }}>
      <View style={{ position: 'absolute', left: r.w * 0.1, top: r.h * 0.5, width: bw, height: bh, borderRadius: 6, backgroundColor: sc.phBarBg, alignItems: 'center', justifyContent: 'center' }}>
        <Svg width={28} height={28} viewBox="0 0 28 28" fill="none">
          <Path d="M3.5 5.832V22.165M9.333 5.832V22.165M14 5.832V22.165M19.833 5.832V22.165M24.5 5.832V22.165" stroke={sc.phBarline} strokeWidth={1.6333} strokeLinecap="round" />
        </Svg>
      </View>
    </View>
  );
}

// ---- Нақты камера (Android/iOS) ----
type Live = { id: string; frame: Rect4; tone: ScanItem['tone']; label: string; card?: ScanCardData; seen: number };

async function resolve(code: string): Promise<{ tone: ScanItem['tone']; label: string; card?: ScanCardData }> {
  try {
    const r = await api.barcode(code);
    const c = r.candidates?.[0];
    if (!c || c.kind !== 'company') return { tone: 'missing', label: t('scan.notFound') };
    const left = daysLeft(c.date_end);
    const tone: ScanItem['tone'] = c.status === 'active' ? (left !== null && left <= 30 ? 'soon' : 'halal') : 'expired';
    const text = tone === 'halal' ? t('scan.halal') : tone === 'soon' ? t('scan.soon') : t('scan.expired');
    return { tone, label: text, card: { title: c.title, subtitle: c.region || '', tone, markerText: tone === 'soon' ? t('scan.soonLong') : text } };
  } catch { return { tone: 'missing', label: t('scan.notFound') }; }
}

function LiveCamera() {
  const [perm, ask] = useCameraPermissions();
  const [items, setItems] = useState<Live[]>([]);
  const cache = useRef(new Map<string, Awaited<ReturnType<typeof resolve>>>());
  useEffect(() => { if (perm && !perm.granted && perm.canAskAgain) ask(); }, [perm]);
  useEffect(() => {
    const id = setInterval(() => setItems((l) => l.filter((x) => Date.now() - x.seen < 1200)), 400);
    return () => clearInterval(id);
  }, []);
  const onScan = async (e: any) => {
    const b = e.bounds; const code: string = e.data;
    if (!b) return;
    const pad = 24;
    const frame = { x: Math.max(0, b.origin.x - pad), y: Math.max(40, b.origin.y - pad * 2), w: b.size.width + pad * 2, h: b.size.height + pad * 4 };
    let info = cache.current.get(code);
    if (!info) { setItems((l) => upsert(l, code, frame, { tone: 'searching', label: t('scan.searching') })); info = await resolve(code); cache.current.set(code, info); }
    setItems((l) => upsert(l, code, frame, info!));
  };
  useEffect(() => { permStore.set(!!perm && !perm.granted && !perm.canAskAgain); return () => permStore.set(false); }, [perm]);
  if (perm && !perm.granted && !perm.canAskAgain) return <Denied />;
  if (!perm?.granted) return null;
  const shown: ScanItem[] = items.map((x, i) => ({ id: x.id, frame: x.frame, tone: x.tone, label: items.length > 1 ? `${i + 1} · ${x.label}` : x.label, card: x.card && { ...x.card, num: i + 1 } }));
  return (
    <View style={{ flex: 1 }}>
      <CameraView style={{ position: 'absolute', inset: 0 }} facing="back" onBarcodeScanned={onScan}
        barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'upc_e', 'qr'] }} />
      <Overlay items={shown} />
    </View>
  );
}
function Denied() {
  const { c, scheme } = useTheme();
  const top = useTopInset();
  return (
    <View style={{ flex: 1, backgroundColor: scheme === 'dark' ? '#000000' : '#111111' }}>
      <Pressable onPress={goBack} accessibilityRole="button" style={{ position: 'absolute', left: 20, top: top + 8, width: 40, height: 40, borderRadius: 999, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="chevL20" color={c.textPrimary} />
      </Pressable>
      <View style={{ position: 'absolute', left: 30, top: top + (280 - 48) }}>
        <CameraDenied onSettings={() => Linking.openSettings()} onManual={() => router.navigate('/chat')} />
      </View>
    </View>
  );
}
function upsert(l: Live[], id: string, frame: Rect4, info: { tone: ScanItem['tone']; label: string; card?: ScanCardData }): Live[] {
  const rest = l.filter((x) => x.id !== id);
  const prev = l.find((x) => x.id === id);
  const next = { id, frame, ...info, seen: Date.now() };
  return prev ? l.map((x) => (x.id === id ? next : x)) : [...rest, next];
}

function Overlay({ items }: { items: ScanItem[] }) {
  return (
    <>
      {items.map((it) => <ScanCell key={'c' + it.id} frame={it.frame} tone={it.tone} />)}
      {items.map((it) => <ScanLabel key={'l' + it.id} frame={it.frame} tone={it.tone} text={it.label} />)}
      <ScanCards cards={items.filter((i) => i.card).map((i) => i.card!)} />
    </>
  );
}

export default function Scanner() {
  const { scheme } = useTheme();
  const demo = useMemo(demoNumber, []);
  const web = Platform.OS === 'web';
  const deniedDemo = web && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === 'scan-denied';
  if (deniedDemo) return <Denied />;
  const st = demoStates[demo ?? 1];
  return (
    <View style={{ flex: 1, backgroundColor: scanColors[scheme].camBg }}>
      {web ? (
        <>
          <DemoBackdrop st={st} />
          <Overlay items={st.items} />
        </>
      ) : <LiveCamera />}
    </View>
  );
}
