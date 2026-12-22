import React, { useCallback, useRef, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, Text, TextInput, Vibration, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { useKeyboardHeight } from '../theme/useKeyboardHeight';
import { type } from '../theme/type';
import { t } from '../i18n';
import { api, ApiItem } from '../api/client';
import { Icon } from '../components/Icon';
import { useTabSpace } from '../components/TabBar';
import { toneColors } from '../components/AnswerCard';
import { toCardModel } from '../components/cardModel';
import { FadeIn } from '../components/FadeIn';
import { CameraDenied } from '../states/StateParts';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { chatStore } from '../chat/store';
import { ask } from '../chat/send';
import { scanStore, ScanTone } from './scanStore';

type Result = { code: string; loading?: boolean; items?: ApiItem[]; error?: boolean };

export function LiveScanner() {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  const space = useTabSpace();
  const kb = useKeyboardHeight();
  const [perm, request] = useCameraPermissions();
  const [active, setActive] = useState(false);
  const [torch, setTorch] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [manual, setManual] = useState<string | null>(null);
  const busy = useRef(false);
  const asked = useRef(false);

  // Камера тек осы таб көрініп тұрғанда жұмыс істейді.
  useFocusEffect(useCallback(() => { setActive(true); return () => { setActive(false); setTorch(false); }; }, []));
  // Камера рұқсаты тек сканер беті ашылғанда сұралады (бет фонда алдын ала салынады).
  useFocusEffect(useCallback(() => {
    if (perm && !perm.granted && perm.canAskAgain && !asked.current) { asked.current = true; request(); }
  }, [perm, request]));

  const check = async (code: string) => {
    busy.current = true;
    setResult({ code, loading: true });
    try {
      const r = await api.barcode(code);
      const items = r.candidates ?? [];
      setResult({ code, items });
      const first = items[0];
      const m = first ? toCardModel(first) : null;
      const tone: ScanTone = !m ? 'missing' : m.tone === 'warn' ? 'soon' : m.tone === 'halal' ? 'halal' : 'expired';
      scanStore.add({ code, at: Date.now(), title: first?.title ?? code, tone });
    } catch {
      setResult({ code, error: true });
    }
  };
  const onScan = ({ data }: { data: string }) => {
    if (busy.current || !/^\d{6,14}$/.test(data)) return;
    Vibration.vibrate(40);
    check(data);
  };
  const reset = () => { busy.current = false; setResult(null); };
  const askChat = (q: string) => { reset(); chatStore.newChat(); router.navigate('/chat'); ask(q); };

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
      style={{ width: 38, height: 38, borderRadius: 19, backgroundColor: lit ? '#ffffff' : 'rgba(0,0,0,0.45)', alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={icon} color={lit ? '#000000' : '#ffffff'} size={18} />
    </Pressable>
  );
  const m = result?.items?.[0] ? toCardModel(result.items[0]) : null;
  const tone = m ? toneColors(c, m.tone) : null;
  return (
    <View style={{ flex: 1, backgroundColor: '#000' }}>
      {active ? (
        <CameraView style={{ position: 'absolute', inset: 0 }} facing="back" enableTorch={torch}
          onBarcodeScanned={result || manual !== null ? undefined : onScan}
          barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'upc_e'] }} />
      ) : null}
      <View style={{ position: 'absolute', left: 14, right: 14, top: insets.top + 8, flexDirection: 'row', justifyContent: 'space-between' }}>
        {round('chevL20', t('prof.back'), () => router.navigate('/chat'))}
        {round('bolt', t('scan.torch'), () => setTorch((v) => !v), torch)}
      </View>
      {!result && manual === null ? (
        <View pointerEvents="box-none" style={{ position: 'absolute', inset: 0, alignItems: 'center', justifyContent: 'center', gap: 14 }}>
          <View pointerEvents="none" style={{ width: 260, height: 160, borderRadius: 18, borderWidth: 3, borderColor: '#ffffff' }} />
          <Text style={{ ...type.body, color: '#ffffff', textShadowColor: '#000', textShadowRadius: 6 }}>{t('scan.hint')}</Text>
          <Pressable onPress={() => setManual('')} accessibilityRole="button" style={{ paddingHorizontal: 16, height: 36, borderRadius: 18, backgroundColor: 'rgba(0,0,0,0.55)', justifyContent: 'center' }}>
            <Text style={{ ...type.bodyStrong, color: '#ffffff' }}>{t('scan.manual')}</Text>
          </Pressable>
        </View>
      ) : null}
      {manual !== null || result ? (
        <FadeIn from={24} style={{ position: 'absolute', left: 10, right: 10, bottom: kb ? kb + 8 : space + 8 }}>
          <View style={{ borderRadius: 20, backgroundColor: c.bgBase, padding: 14, gap: 10 }}>
            {manual !== null ? (
              <>
                <TextInput autoFocus value={manual} onChangeText={(v) => setManual(v.replace(/\D/g, '').slice(0, 14))} keyboardType="number-pad" placeholder="4870000000000" placeholderTextColor={c.textTertiary}
                  style={{ ...type.title, color: c.textPrimary, borderWidth: 1, borderColor: c.borderDefault, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 8 }} />
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <OutlineButton label={t('hist.cancel')} onPress={() => setManual(null)} flex={1} />
                  <PrimaryButton label={t('scan.check')} flex={1} onPress={() => { const code = manual; if (code.length < 6) return; setManual(null); check(code); }} />
                </View>
              </>
            ) : result!.loading ? (
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, height: 32 }}>
                <ActivityIndicator color={c.brandPrimary} />
                <Text style={{ ...type.body, color: c.textPrimary }}>{t('scan.searching')} · {result!.code}</Text>
              </View>
            ) : (
              <>
                <Text style={{ ...type.label, color: c.textTertiary }}>{result!.code}</Text>
                {result!.error ? <Text style={{ ...type.body, color: c.textPrimary }}>{t('scan.error')}</Text>
                  : m && tone ? (
                    <>
                      <Text style={{ ...type.heading, color: c.textPrimary }}>{m.title}</Text>
                      <View style={{ alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, backgroundColor: tone.bg }}>
                        <Text style={{ ...type.labelStrong, color: tone.fg }}>{m.bannerTitle}</Text>
                      </View>
                      <Text style={{ ...type.label, color: c.textSecondary }}>{t('scan.possible')}</Text>
                    </>
                  ) : <Text style={{ ...type.body, color: c.textPrimary }}>{t('scan.notInDb')}</Text>}
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <OutlineButton label={t('scan.again')} onPress={reset} flex={1} />
                  {result!.error ? <PrimaryButton label={t('st.retry')} flex={1} onPress={() => check(result!.code)} />
                    : <PrimaryButton label={t('scan.ask')} flex={1} onPress={() => askChat(m ? m.title : result!.code)} />}
                </View>
              </>
            )}
          </View>
        </FadeIn>
      ) : null}
    </View>
  );
}
