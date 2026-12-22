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
  const [list, setList] = useState<PlaceDetail[]>(placesStore.get());
  const [me, setMe] = useState<{ lat: number; lon: number } | null>(null);
  const [status, setStatus] = useState<'idle' | 'loading' | 'denied' | 'nofix' | 'empty' | 'error'>('idle');
  // Бет ашылғанда чаттан нәтиже келмеген болса, жақын орындарды өзіміз жүктейміз (2 → 5 км).
  const locate = React.useCallback(async () => {
    setStatus('loading');
    try {
      const loc = await currentLocation().catch(() => undefined);
      if (loc === undefined) { setStatus('nofix'); return; }
      if (!loc) { setStatus('denied'); return; }
      setMe(loc);
      let r = await api.places(loc.lat, loc.lon, 2, 5);
      if (!r.items.length) r = await api.places(loc.lat, loc.lon, 5, 5);
      if (r.items.length) placesStore.set(r.items.map((p) => toPlaceDetail(p)));
      setStatus(r.items.length ? 'idle' : 'empty');
    } catch { setStatus('error'); }
  }, []);
  // Фонда алдын ала жүктеу: рұқсат бұрын берілген болса, бет ашылғанша орындар мен карта дайын тұрады.
  React.useEffect(() => {
    if (demo || Platform.OS === 'web') return;
    Location.getForegroundPermissionsAsync().then((p) => { if (p.status === 'granted' && !placesStore.get().length) locate(); }).catch(() => {});
  }, [demo, locate]);
  useFocusEffect(React.useCallback(() => {
    if (!demo && Platform.OS !== 'web' && !placesStore.get().length) locate();
  }, [demo, locate]));
  const [idx, setIdx] = useState(0);
  const [sheetH, setSheetH] = useState(0);
  useEffect(() => placesStore.subscribe(() => { setList(placesStore.get()); setIdx(0); }), []);
  const sel = demo ? DEMO : list[idx] ?? list[0];
  const spec = demo ? MAP_FULL : { ...MAP_FULL, pins: MAP_FULL.pins.slice(0, Math.max(list.length, 1)).map((p, i) => ({ ...p, selected: i === idx })) };
  const [boxH, setBoxH] = useState<number>(REF.height);
  return (
    <View style={{ flex: 1, backgroundColor: c.bgSurface2 }}>
      <View style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0, overflow: 'hidden' }} onLayout={(e) => setBoxH(e.nativeEvent.layout.height)}>
        <PlaceMap spec={spec} points={demo ? [] : toPoints(list)} me={me ?? undefined} selected={idx} onSelect={setIdx} bottomPadding={sheetH} width="100%" height={boxH} />
      </View>
      <Pressable onPress={() => router.navigate('/chat')} accessibilityLabel="Артқа"
        style={{ position: 'absolute', left: 16, top: top + (56 - REF.insetTop), width: 44, height: 44, borderRadius: 999, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="chevL" color={c.textPrimary} size={22} />
      </Pressable>
      {sel ? (
        <View onLayout={(e) => setSheetH(e.nativeEvent.layout.height + space)} style={{ position: 'absolute', left: 10, right: 10, bottom: space + 6, borderRadius: 28, backgroundColor: c.bgBase, elevation: 8, shadowColor: '#000', shadowOpacity: 0.14, shadowRadius: 16, shadowOffset: { width: 0, height: 4 } }}>
          <View style={{ alignItems: 'center', gap: 12, paddingTop: 10, paddingBottom: 16, paddingHorizontal: 16 }}>
            <View style={{ width: 40, height: 4, borderRadius: 999, backgroundColor: c.borderStrong }} />
            <View style={{ alignSelf: 'stretch', gap: 4 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Text numberOfLines={1} style={{ flex: 1, ...type.title, color: c.textPrimary }}>{sel.title}</Text>
                <StatusBadge tone={sel.tone} text={sel.badge} />
              </View>
              <Text style={{ ...type.label, color: c.textSecondary }}>{sel.subtitle}</Text>
            </View>
            {sel.cert ? (
              <View style={{ alignSelf: 'stretch', flexDirection: 'row', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 14, backgroundColor: c.bgSurface }}>
                <Icon name="info" color={c.textSecondary} size={16} />
                <Text style={{ flex: 1, ...type.label, color: c.textSecondary }}>{sel.cert}</Text>
              </View>
            ) : null}
            <View style={{ alignSelf: 'stretch', flexDirection: 'row', gap: 8 }}>
              <PrimaryButton label={t('place.route')} flex={175.5} onPress={async () => { if (!(await openRoute(sel))) Alert.alert(t('place.routeFail')); }} />
              <OutlineButton label={t('place.shareBtn')} flex={177.5} onPress={async () => {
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
