import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Platform, Pressable, Text, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import * as Location from 'expo-location';
import { useTabSpace } from '../../src/components/TabBar';
import { api } from '../../src/api/client';
import { toPlaceDetail } from '../../src/places/mapPlaces';
import { currentLocation } from '../../src/chat/send';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { REF } from '../../src/theme/tokens';
import { Icon } from '../../src/components/Icon';
import { PlaceMap } from '../../src/places/PlaceMap';
import { toPoints } from '../../src/places/points';
import { openRoute, sharePlace } from '../../src/places/actions';
import { MAP_FULL, OutlineButton, PrimaryButton, StatusBadge } from '../../src/places/PlacesParts';
import { PlaceDetail, placesStore } from '../../src/places/store';
import { t } from '../../src/i18n';
import { type } from '../../src/theme/type';

const DEMO: PlaceDetail = { id: '1', title: '«Улан» кафесі', subtitle: 'Кафе · Абай даңғ. 12 · 350 м · жаяу 5 мин', cert: 'Сертификат № 0451-KZ · 31.12.2027 дейін жарамды', tone: 'halal', badge: 'Халал' };

function isDemo(): boolean {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return false;
  return new URLSearchParams(window.location.search).get('demo') === 'places-3';
}

// Figma «3 · Толық карта»: толық экран карта, «Артқа», төменгі парақта таңдалған орын.
export default function Places() {
  const { c } = useTheme();
  const top = useTopInset();
  const space = useTabSpace();
  const demo = useMemo(isDemo, []);
  const [list, setList] = useState<PlaceDetail[]>([]); // қала бойынша барлық мекеме, жақыннан алысқа
  const [me, setMe] = useState<{ lat: number; lon: number } | null>(null);
  const [status, setStatus] = useState<'idle' | 'loading' | 'denied' | 'nofix' | 'empty' | 'error'>('idle');
  const [pick, setPick] = useState<PlaceDetail | null>(() => placesStore.get()[placesStore.selected()] ?? null);
  const loading = React.useRef(false);
  const locate = React.useCallback(async () => {
    if (loading.current) return;
    loading.current = true;
    setStatus('loading');
    try {
      const loc = await currentLocation().catch(() => undefined);
      if (loc === undefined) setStatus('nofix');
      else if (!loc) setStatus('denied');
      else {
        setMe(loc);
        // 30 км — қала түгел кіреді; қайсысы жақын екенін пайдаланушы картадан өзі көреді.
        const r = await api.places(loc.lat, loc.lon, 30, 1500);
        setList(r.items.map((p) => toPlaceDetail(p)));
        setStatus(r.items.length ? 'idle' : 'empty');
      }
    } catch { setStatus('error'); }
    loading.current = false;
  }, []);
  // Фонда алдын ала жүктеу: рұқсат бұрын берілген болса, бет ашылғанша орындар мен карта дайын тұрады.
  React.useEffect(() => {
    if (demo || Platform.OS === 'web') return;
    Location.getForegroundPermissionsAsync().then((p) => { if (p.status === 'granted') locate(); }).catch(() => {});
  }, [demo, locate]);
  useFocusEffect(React.useCallback(() => {
    if (!demo && !list.length) locate();
  }, [demo, list.length, locate]));
  const [sheetH, setSheetH] = useState(0);
  // Чатта басылған орын картада таңдалып көрсетіледі.
  useEffect(() => placesStore.subscribe(() => { setPick(placesStore.get()[placesStore.selected()] ?? null); }), []);
  const all = useMemo(() => {
    const extra = placesStore.get().filter((p) => !list.some((x) => x.id === p.id));
    return list.length ? [...list, ...extra] : placesStore.get();
  }, [list, pick]);
  const found = pick ? all.findIndex((p) => p.id === pick.id) : -1;
  const idx = found >= 0 ? found : 0;
  const sel = demo ? DEMO : all[idx];
  const spec = demo ? MAP_FULL : { ...MAP_FULL, pins: MAP_FULL.pins.slice(0, Math.min(Math.max(all.length, 1), MAP_FULL.pins.length)).map((p, i) => ({ ...p, selected: i === idx })) };
  const center = pick && typeof pick.lat === 'number' ? { lat: pick.lat, lon: pick.lon as number, delta: 0.012 } : me ? { ...me, delta: 0.05 } : undefined;
  const [boxH, setBoxH] = useState<number>(REF.height);
  return (
    <View style={{ flex: 1, backgroundColor: c.bgSurface2 }}>
      <View style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0, overflow: 'hidden' }} onLayout={(e) => setBoxH(e.nativeEvent.layout.height)}>
        <PlaceMap spec={spec} points={demo ? [] : toPoints(all)} me={me ?? undefined} selected={idx} focus={center} onSelect={(i) => setPick(all[i] ?? null)} bottomPadding={sheetH} width="100%" height={boxH} />
      </View>
      <Pressable onPress={() => router.navigate('/chat')} accessibilityLabel="Артқа"
        style={{ position: 'absolute', left: 16, top: top + (56 - REF.insetTop), width: 44, height: 44, borderRadius: 999, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="chevL" color={c.textPrimary} size={22} />
      </Pressable>
      {sel ? (
        <View onLayout={(e) => setSheetH(e.nativeEvent.layout.height + space)} style={{ position: 'absolute', left: 10, right: 10, bottom: space + 6, borderRadius: 20, backgroundColor: c.bgBase, elevation: 8, shadowColor: '#000', shadowOpacity: 0.14, shadowRadius: 16, shadowOffset: { width: 0, height: 4 } }}>
          <View style={{ gap: 8, padding: 12 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <Text numberOfLines={1} style={{ flex: 1, ...type.chatStrong, color: c.textPrimary }}>{sel.title}</Text>
              <StatusBadge tone={sel.tone} text={sel.badge} />
            </View>
            <Text numberOfLines={2} style={{ ...type.label, color: c.textSecondary }}>{[sel.subtitle, sel.cert].filter(Boolean).join(' · ')}</Text>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <PrimaryButton small label={t('place.route')} flex={1} onPress={async () => { if (!(await openRoute(sel))) Alert.alert(t('place.routeFail')); }} />
              <OutlineButton small label={t('place.shareBtn')} flex={1} onPress={async () => {
                const r = await sharePlace(sel);
                if (r !== 'shared') Alert.alert(t(r === 'copied' ? 'place.copied' : 'place.shareFail'));
              }} />
            </View>
          </View>
        </View>
      ) : (
        <View style={{ position: 'absolute', left: 16, right: 16, bottom: space + 8, padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.bgBase, alignItems: 'center' }}>
          {status === 'loading' ? <ActivityIndicator color={c.brandPrimary} /> : null}
          <Text style={{ ...type.body, color: c.textPrimary, textAlign: 'center' }}>
            {t(status === 'loading' ? 'map.loading' : status === 'denied' ? 'map.need' : status === 'empty' ? 'place.none' : status === 'error' ? 'scan.error' : status === 'nofix' ? 'map.nofix' : 'place.emptyMap')}
          </Text>
          {status === 'denied' || status === 'nofix' || status === 'error' || status === 'idle' ? (
            <View style={{ alignSelf: 'stretch' }}><PrimaryButton label={t('map.locate')} onPress={locate} /></View>
          ) : null}
        </View>
      )}
    </View>
  );
}
