import React, { useEffect, useMemo, useState } from 'react';
import { Alert, Platform, Pressable, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { REF } from '../../src/theme/tokens';
import { font } from '../../src/theme/fonts';
import { Icon } from '../../src/components/Icon';
import { PlaceMap } from '../../src/places/PlaceMap';
import { toPoints } from '../../src/places/points';
import { openRoute, sharePlace } from '../../src/places/actions';
import { MAP_FULL, OutlineButton, PrimaryButton, StatusBadge } from '../../src/places/PlacesParts';
import { PlaceDetail, placesStore } from '../../src/places/store';
import { t } from '../../src/i18n';

const DEMO: PlaceDetail = { id: '1', title: '«Улан» кафесі', subtitle: 'Кафе · Абай даңғ. 12 · 350 м · жаяу 5 мин', cert: 'Сертификат № 0451-KZ · 31.12.2027 дейін жарамды', tone: 'halal', badge: 'Халал' };

function isDemo(): boolean {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return false;
  return new URLSearchParams(window.location.search).get('demo') === 'places-3';
}

// Figma «3 · Толық карта»: толық экран карта, «Артқа», төменгі парақта таңдалған орын.
export default function Places() {
  const { c } = useTheme();
  const top = useTopInset();
  const demo = useMemo(isDemo, []);
  const [list, setList] = useState<PlaceDetail[]>(placesStore.get());
  const [idx, setIdx] = useState(0);
  const [sheetH, setSheetH] = useState(0);
  useEffect(() => placesStore.subscribe(() => { setList(placesStore.get()); setIdx(0); }), []);
  const sel = demo ? DEMO : list[idx] ?? list[0];
  const spec = demo ? MAP_FULL : { ...MAP_FULL, pins: MAP_FULL.pins.slice(0, Math.max(list.length, 1)).map((p, i) => ({ ...p, selected: i === idx })) };
  const [boxH, setBoxH] = useState<number>(REF.height);
  return (
    <View style={{ flex: 1, backgroundColor: c.bgSurface2 }}>
      <View style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0, overflow: 'hidden' }} onLayout={(e) => setBoxH(e.nativeEvent.layout.height)}>
        <PlaceMap spec={spec} points={demo ? [] : toPoints(list)} selected={idx} onSelect={setIdx} bottomPadding={sheetH} width="100%" height={boxH} />
      </View>
      <Pressable onPress={() => router.navigate('/chat')} accessibilityLabel="Артқа"
        style={{ position: 'absolute', left: 16, top: top + (56 - REF.insetTop), width: 44, height: 44, borderRadius: 999, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="chevL" color={c.textPrimary} size={22} />
      </Pressable>
      {sel ? (
        <View onLayout={(e) => setSheetH(e.nativeEvent.layout.height)} style={{ position: 'absolute', left: 0, right: 0, bottom: 0, backgroundColor: 'transparent' }}>
          <View style={{ alignItems: 'center', gap: 12, paddingTop: 10, paddingBottom: 28, paddingHorizontal: 16, backgroundColor: c.bgBase, borderTopLeftRadius: 28, borderTopRightRadius: 28 }}>
            <View style={{ width: 40, height: 4, borderRadius: 999, backgroundColor: c.borderStrong }} />
            <View style={{ alignSelf: 'stretch', gap: 4 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>{sel.title}</Text>
                <StatusBadge tone={sel.tone} text={sel.badge} />
              </View>
              <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{sel.subtitle}</Text>
            </View>
            {sel.cert ? (
              <View style={{ alignSelf: 'stretch', flexDirection: 'row', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 14, backgroundColor: c.bgSurface }}>
                <Icon name="info" color={c.textSecondary} size={16} />
                <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>{sel.cert}</Text>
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
        <View style={{ position: 'absolute', left: 32, right: 32, top: 300, alignItems: 'center' }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: c.textSecondary, textAlign: 'center' }}>{t('place.emptyMap')}</Text>
        </View>
      )}
    </View>
  );
}
