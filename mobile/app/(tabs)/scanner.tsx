import React, { useEffect, useMemo } from 'react';
import Animated, { FadeIn, FadeOut } from 'react-native-reanimated';
import { BackHandler } from 'react-native';
import { ScanHistory } from '../../src/scanner/ScanHistory';
import { scanStore, useScanView } from '../../src/scanner/scanStore';
import { BetaNote } from '../../src/components/BetaTag';
import { useTabSpace } from '../../src/components/TabBar';
import { Platform, View } from 'react-native';
import { CameraDenied } from '../../src/states/StateParts';
import Svg, { Rect, Path } from 'react-native-svg';
import { useTheme } from '../../src/theme/useTheme';
import { font } from '../../src/theme/fonts';
import { scanColors, ph as phColors } from '../../src/scanner/scanTheme';
import { ScanCards, ScanCell, ScanItem, ScanLabel, ScanCardData, Rect4 } from '../../src/scanner/ScanParts';
import { demoStates, DemoState } from '../../src/scanner/demoStates';
import { LiveScanner } from '../../src/scanner/LiveScanner';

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
  const view = useScanView();
  const space = useTabSpace();
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (scanStore.getView() !== 'history') return false;
      scanStore.setView('camera');
      return true;
    });
    return () => sub.remove();
  }, []);
  const web = Platform.OS === 'web';
  const deniedDemo = web && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === 'scan-denied';
  if (deniedDemo) return <CameraDenied />;
  const st = demoStates[demo ?? 1];
  return (
    <View style={{ flex: 1, backgroundColor: scanColors[scheme].camBg }}>
      {web ? (
        <>
          <DemoBackdrop st={st} />
          <Overlay items={st.items} />
        </>
      ) : <LiveScanner />}
      <BetaNote />
      {/* Тарих камераның үстінен ашылады: камера өшпейді, қайтқанда лезде дайын. */}
      {view === 'history' ? (
        <Animated.View entering={FadeIn.duration(160)} exiting={FadeOut.duration(140)} style={{ position: 'absolute', inset: 0 }}>
          <ScanHistory bottom={space + 16} onBack={() => scanStore.setView('camera')} />
        </Animated.View>
      ) : null}
    </View>
  );
}
