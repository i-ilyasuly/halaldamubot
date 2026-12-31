import React, { useState } from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';
import { Icon } from '../src/components/Icon';
import { useHue } from '../src/theme/hue';
import { goBack } from '../src/profile/ProfileParts';
import { placePageStore } from '../src/places/placePageStore';
import { savedStore, useSaved, SavedItem } from '../src/saved/savedStore';
import { kindOf, Tone } from '../src/components/AnswerCard';
import { Status } from '../src/components/Status';
import { t } from '../src/i18n';
import { type } from '../src/theme/type';

// Figma 134:2219 «Сақталғандар».
// Вебте (тек салыстыру үшін): ?demo=saved — Figma мысал деректері.
if (Platform.OS === 'web' && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === 'saved') {
  const d = (title: string, sub: string, badge: string, tone: Tone): SavedItem => ({ key: title, group: 'product', title, sub, badge, tone });
  savedStore.seed([d('Рахат шоколады', '«Рахат» АҚ', 'Халал', 'halal'), d('Алтын Дән ұны', '«Алтын Дән» ЖШС', 'Халал', 'halal'), d('Рахат-Нан печеньесі', '«Рахат-Нан» ЖК', 'Мерзімі аяқталған', 'expired'), d('Нұр сүті', '«Нұр» ЖШС', 'Мерзімі таяу', 'warn'), d('Қазақстан наны', '«Нан» ЖШС', 'Халал', 'halal')]);
}

export default function Saved() {
  const { c, scheme } = useTheme();
  const hue = useHue();
  const top = useTopInset();
  const all = useSaved();
  const [tab, setTab] = useState<'product' | 'place'>('product');
  const list = all.filter((i) => i.group === tab);
  const dy = top - 48; // Figma эталоны: inset 48
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <Pressable onPress={goBack} accessibilityRole="button" accessibilityLabel={t('prof.back')}
        style={{ position: 'absolute', left: 20, top: 58 + dy, width: 44, height: 44, borderRadius: 22, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="backBig" color={c.textPrimary} />
      </Pressable>
      <Text style={{ position: 'absolute', left: 76, top: 66 + dy, ...type.title, color: c.textPrimary }}>{t('st.saved')}</Text>
      <View style={{ position: 'absolute', left: 20, right: 20, top: 126 + dy, height: 44, borderRadius: 18, padding: 4, gap: 4, flexDirection: 'row', backgroundColor: c.bgSurface }}>
        {(['product', 'place'] as const).map((k) => (
          <Pressable key={k} onPress={() => setTab(k)} accessibilityRole="tab"
            style={[{ flex: 1, height: 36, borderRadius: 14, alignItems: 'center', justifyContent: 'center' }, tab === k ? { backgroundColor: scheme === 'dark' ? c.bgSurface2 : '#ffffff', shadowColor: '#000', shadowOpacity: 0.08, shadowRadius: 6, shadowOffset: { width: 0, height: 2 }, elevation: 2 } : null]}>
            <Text style={{ ...type.bodyStrong, color: tab === k ? c.textPrimary : c.textSecondary }}>{t(k === 'product' ? 'saved.products' : 'saved.places')}</Text>
          </Pressable>
        ))}
      </View>
      <ScrollView style={{ position: 'absolute', left: 0, right: 0, top: 192 + dy, bottom: 0 }} contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: 24, gap: 10 }}>
        {list.length === 0 ? (
          <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t(tab === 'product' ? 'saved.empty' : 'saved.emptyPlaces')}</Text>
        ) : list.map((i) => {
          const isPlace = i.group === 'place' && i.key.startsWith('place|');
          return (
          <Pressable
            key={i.key}
            disabled={!isPlace}
            onPress={() => {
              if (!isPlace) return;
              const id = i.key.slice(6);
              const tone = i.tone === 'haram' || i.tone === 'expired' || i.tone === 'warn' ? i.tone : 'halal';
              placePageStore.open({ id, title: i.title, subtitle: i.sub, cert: '', tone, badge: i.badge, address: i.sub });
              router.push({ pathname: '/place', params: { id } });
            }}
            style={{ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 18, backgroundColor: c.bgSurface }}
          >
            <View style={{ width: 56, height: 56, borderRadius: 14, backgroundColor: scheme === 'dark' ? c.bgSurface2 : '#e6eae6', alignItems: 'center', justifyContent: 'center' }}>
              <Icon name="savedImg" color="#a5a5ad" />
            </View>
            <View style={{ flex: 1, gap: 3, alignItems: 'flex-start' }}>
              <Text style={{ ...type.heading, color: c.textPrimary }}>{i.title}</Text>
              <Text numberOfLines={1} style={{ ...type.label, color: c.textSecondary }}>{i.sub}</Text>
              <Status kind={i.kind ?? kindOf(i.tone)} text={i.badge} />
            </View>
            <Pressable onPress={(e) => { e.stopPropagation?.(); savedStore.remove(i.key); }} hitSlop={10} accessibilityRole="button" accessibilityLabel="remove">
              <Icon name="bookmark" color={hue('bookmark', c.textPrimary)} size={22} />
            </Pressable>
          </Pressable>
          );
        })}
      </ScrollView>
    </View>
  );
}
