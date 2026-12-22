// Ш-018: тірі камера. Әр штрих-кодқа бөлек «ұяшық» жабысады, статусы ұяшық үстінде тұрады,
// базада бар болса астында карточка шыға келеді; өнім кадрдан кетсе, белгілері де өшеді.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Image, Linking, Pressable, ScrollView, Text, TextInput, Vibration, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { BarcodeScanningResult, CameraView, useCameraPermissions } from 'expo-camera';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { useKeyboardHeight } from '../theme/useKeyboardHeight';
import { type } from '../theme/type';
import { Key, t } from '../i18n';
import { api, ApiItem } from '../api/client';
import { Icon } from '../components/Icon';
import { useTabSpace } from '../components/TabBar';
import { toneColors, Tone } from '../components/AnswerCard';
import { toCardModel } from '../components/cardModel';
import { CameraDenied } from '../states/StateParts';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { chatStore } from '../chat/store';
import { ask } from '../chat/send';
import { ScanCell, ScanLabel } from './ScanParts';
import type { ScanTone } from './scanTheme';
import { scanStore } from './scanStore';

type Found = { tone: ScanTone; item?: ApiItem & { image_url?: string }; error?: boolean };
type Track = { code: string; x: number; y: number; w: number; h: number; seen: number };

const LOST_MS = 650;        // осынша уақыт көрінбесе, ұяшық өшеді
const WARM_MS = 120_000;    // табтан шыққан соң камера осынша уақыт дайын тұрады (қайта ашу лезде)
const MAX_TRACKS = 4;
const LABEL: Record<ScanTone, Key> = { searching: 'scan.searching', halal: 'scan.maybeHalal', soon: 'scan.soon', expired: 'scan.expired', missing: 'scan.notFound' };

const toneOfItem = (item?: ApiItem): ScanTone => {
  if (!item) return 'missing';
  const m = toCardModel(item);
  return m.tone === 'halal' ? 'halal' : m.tone === 'warn' || m.tone === 'doubt' ? 'soon' : 'expired';
};

export function LiveScanner() {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  const space = useTabSpace();
  const kb = useKeyboardHeight();
  const [perm, request] = useCameraPermissions();
  const [camera, setCamera] = useState(false); // камера қосулы ма
  const [focused, setFocused] = useState(false);
  const [torch, setTorch] = useState(false);
  const [manual, setManual] = useState<string | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [typed, setTyped] = useState<string | null>(null); // қолмен енгізілген код
  const [found, setFound] = useState<Record<string, Found>>({});
  const live = useRef(new Map<string, Track>());
  const results = useRef(new Map<string, Found>());
  const asked = useRef(false);
  const cool = useRef<ReturnType<typeof setTimeout> | null>(null);
  const painted = useRef(0);

  useFocusEffect(useCallback(() => {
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
      const item = (await api.barcode(code)).candidates?.[0];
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
      live.current.forEach((tr, code) => { if (Date.now() - tr.seen > LOST_MS) { live.current.delete(code); changed = true; } });
      if (changed) paint();
    }, 150);
    return () => clearInterval(timer);
  }, [focused]); // eslint-disable-line react-hooks/exhaustive-deps

  const askChat = (q: string) => { setTyped(null); chatStore.newChat(); router.navigate('/chat'); ask(q); };

  if (!perm) return <View style={{ flex: 1, backgroundColor: '#000' }} />;
  if (!perm.granted) {
    return (
      <View style={{ flex: 1, backgroundColor: '#111111', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
        <CameraDenied onSettings={() => (perm.canAskAgain ? request() : Linking.openSettings())} onManual={() => router.navigate('/chat')} />
      </View>
    );
  }
  const round = (icon: 'bolt' | 'chevL20', label: string, on: () => void, lit?: boolean) => (
    <Pressable onPress={on} accessibilityRole="button" accessibilityLabel={label}
      style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: lit ? '#ffffff' : 'rgba(0,0,0,0.45)', alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={icon} color={lit ? '#000000' : '#ffffff'} size={18} />
    </Pressable>
  );
  // Карточка: кадрда тұрған (немесе қолмен енгізілген) және базадан табылғандар.
  const codes = typed ? [typed] : tracks.map((x) => x.code);
  const cards = codes.filter((code) => found[code]?.item);
  return (
    <View style={{ flex: 1, backgroundColor: '#000' }}>
      {camera ? (
        <CameraView style={{ position: 'absolute', inset: 0 }} facing="back" enableTorch={torch}
          onBarcodeScanned={focused && manual === null && !typed ? onScan : undefined}
          barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'upc_e'] }} />
      ) : null}
      {tracks.map((tr) => <Frame key={tr.code} tr={tr} tone={found[tr.code]?.tone ?? 'searching'} label={found[tr.code]?.error ? t('scan.error') : t(LABEL[found[tr.code]?.tone ?? 'searching'])} />)}
      <View style={{ position: 'absolute', left: 14, right: 14, top: insets.top + 8, flexDirection: 'row', justifyContent: 'space-between' }}>
        {round('chevL20', t('prof.back'), () => router.navigate('/chat'))}
        {round('bolt', t('scan.torch'), () => setTorch((v) => !v), torch)}
      </View>

      <View pointerEvents="box-none" style={{ position: 'absolute', left: 10, right: 10, bottom: kb ? kb + 8 : space + 8, gap: 8 }}>
        {manual !== null ? (
          <View style={{ borderRadius: 20, backgroundColor: c.bgBase, padding: 14, gap: 10 }}>
            <TextInput autoFocus value={manual} onChangeText={(v) => setManual(v.replace(/\D/g, '').slice(0, 14))} keyboardType="number-pad" placeholder="4870000000000" placeholderTextColor={c.textTertiary}
              style={{ ...type.title, color: c.textPrimary, borderWidth: 1, borderColor: c.borderDefault, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 8 }} />
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <OutlineButton label={t('hist.cancel')} onPress={() => setManual(null)} flex={1} />
              <PrimaryButton label={t('scan.check')} flex={1} onPress={() => { const code = manual; if (code.length < 6) return; setManual(null); setTyped(code); lookup(code); }} />
            </View>
          </View>
        ) : (
          <>
            {typed && !found[typed]?.item ? (
              <View style={{ borderRadius: 16, backgroundColor: c.bgBase, padding: 14, gap: 10 }}>
                {found[typed]?.tone === 'searching' ? <ActivityIndicator color={c.brandPrimary} /> : <Text style={{ ...type.body, color: c.textPrimary }}>{t(found[typed]?.error ? 'scan.error' : 'scan.notInDb')}</Text>}
              </View>
            ) : null}
            <ScrollView style={{ maxHeight: 250, flexGrow: 0 }} showsVerticalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
              {cards.map((code) => <Card key={code} item={found[code].item!} onPress={() => askChat(found[code].item!.title)} />)}
            </ScrollView>
            <View pointerEvents="box-none" style={{ alignItems: 'center', gap: 8 }}>
              {!cards.length && !tracks.length && !typed ? <Text style={{ ...type.body, color: '#ffffff', textShadowColor: '#000', textShadowRadius: 6 }}>{t('scan.hint')}</Text> : null}
              <Pressable onPress={() => (typed ? setTyped(null) : setManual(''))} accessibilityRole="button" style={{ paddingHorizontal: 16, height: 36, borderRadius: 18, backgroundColor: 'rgba(0,0,0,0.55)', justifyContent: 'center' }}>
                <Text style={{ ...type.bodyStrong, color: '#ffffff' }}>{t(typed ? 'scan.again' : 'scan.manual')}</Text>
              </Pressable>
            </View>
          </>
        )}
      </View>
    </View>
  );
}

// Ұяшық өніммен бірге жылжиды; қозғалысы жұмсартылған.
function Frame({ tr, tone, label }: { tr: Track; tone: ScanTone; label: string }) {
  const x = useSharedValue(tr.x), y = useSharedValue(tr.y);
  useEffect(() => { x.set(withTiming(tr.x, { duration: 90 })); y.set(withTiming(tr.y, { duration: 90 })); }, [tr.x, tr.y, x, y]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateX: x.get() }, { translateY: y.get() }] }));
  const rect = { x: 0, y: 0, w: Math.round(tr.w), h: Math.round(tr.h) };
  return (
    <Animated.View pointerEvents="none" style={[{ position: 'absolute', left: 0, top: 0, width: rect.w, height: rect.h }, st]}>
      <ScanCell frame={rect} tone={tone} />
      <ScanLabel frame={rect} tone={tone} text={label} />
    </Animated.View>
  );
}

function Card({ item, onPress }: { item: ApiItem & { image_url?: string }; onPress: () => void }) {
  const { c } = useTheme();
  const m = toCardModel(item);
  const tone = toneColors(c, m.tone as Tone);
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={{ flexDirection: 'row', gap: 12, padding: 12, borderRadius: 18, backgroundColor: c.bgBase, alignItems: 'center' }}>
      {item.image_url ? <Image source={{ uri: item.image_url }} style={{ width: 48, height: 48, borderRadius: 12, backgroundColor: c.bgSurface }} />
        : <View style={{ width: 48, height: 48, borderRadius: 12, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}><Icon name="tabPlaces" color={c.textTertiary} size={22} /></View>}
      <View style={{ flex: 1, gap: 4 }}>
        <Text numberOfLines={1} style={{ ...type.chatStrong, color: c.textPrimary }}>{m.title}</Text>
        <View style={{ alignSelf: 'flex-start', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, backgroundColor: tone.bg }}>
          <Text numberOfLines={1} style={{ ...type.labelStrong, color: tone.fg }}>{m.bannerTitle}</Text>
        </View>
        <Text numberOfLines={2} style={{ ...type.micro, color: c.textSecondary }}>{t('scan.possible')}</Text>
      </View>
    </Pressable>
  );
}
