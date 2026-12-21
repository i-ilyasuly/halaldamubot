import React, { useState } from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';
import { font } from '../src/theme/fonts';
import { Icon } from '../src/components/Icon';
import { goBack } from '../src/profile/ProfileParts';
import { savedStore, useSaved, SavedItem } from '../src/saved/savedStore';
import type { Tone } from '../src/components/AnswerCard';
import { t } from '../src/i18n';

// Figma 134:2219 «Сақталғандар». Маркер түстері: күндізгі — Figma-дан, түнгі — шамамен.
const MARK: Record<'light' | 'dark', Record<Tone, string>> = {
  light: { halal: '#cdebd6', warn: '#fbe7a0', expired: '#f6c6c2', haram: '#f6c6c2', doubt: '#fbe7a0', unknown: '#e3e3e8' },
  dark: { halal: '#1c4a2d', warn: '#4d3d0e', expired: '#5a2320', haram: '#5a2320', doubt: '#4d3d0e', unknown: '#2c3330' },
};

// Вебте (тек салыстыру үшін): ?demo=saved — Figma мысал деректері.
if (Platform.OS === 'web' && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === 'saved') {
  const d = (title: string, sub: string, badge: string, tone: Tone): SavedItem => ({ key: title, group: 'product', title, sub, badge, tone });
  savedStore.seed([d('Рахат шоколады', '«Рахат» АҚ', 'Халал', 'halal'), d('Алтын Дән ұны', '«Алтын Дән» ЖШС', 'Халал', 'halal'), d('Рахат-Нан печеньесі', '«Рахат-Нан» ЖК', 'Мерзімі аяқталған', 'expired'), d('Нұр сүті', '«Нұр» ЖШС', 'Мерзімі таяу', 'warn'), d('Қазақстан наны', '«Нан» ЖШС', 'Халал', 'halal')]);
}

export default function Saved() {
  const { c, scheme } = useTheme();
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
      <Text style={{ position: 'absolute', left: 76, top: 66 + dy, fontFamily: font.semibold, fontSize: 22, color: c.textPrimary }}>{t('st.saved')}</Text>
      <View style={{ position: 'absolute', left: 20, right: 20, top: 126 + dy, height: 44, borderRadius: 18, padding: 4, gap: 4, flexDirection: 'row', backgroundColor: c.bgSurface }}>
        {(['product', 'place'] as const).map((k) => (
          <Pressable key={k} onPress={() => setTab(k)} accessibilityRole="tab"
            style={[{ flex: 1, height: 36, borderRadius: 14, alignItems: 'center', justifyContent: 'center' }, tab === k ? { backgroundColor: scheme === 'dark' ? c.bgSurface2 : '#ffffff', shadowColor: '#000', shadowOpacity: 0.08, shadowRadius: 6, shadowOffset: { width: 0, height: 2 }, elevation: 2 } : null]}>
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: tab === k ? c.textPrimary : c.textSecondary }}>{t(k === 'product' ? 'saved.products' : 'saved.places')}</Text>
          </Pressable>
        ))}
      </View>
      <ScrollView style={{ position: 'absolute', left: 0, right: 0, top: 192 + dy, bottom: 0 }} contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: 24, gap: 10 }}>
        {list.length === 0 ? (
          <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t(tab === 'product' ? 'saved.empty' : 'saved.emptyPlaces')}</Text>
        ) : list.map((i) => (
          <View key={i.key} style={{ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 18, backgroundColor: c.bgSurface }}>
            <View style={{ width: 56, height: 56, borderRadius: 14, backgroundColor: scheme === 'dark' ? c.bgSurface2 : '#e6eae6', alignItems: 'center', justifyContent: 'center' }}>
              <Icon name="savedImg" color="#a5a5ad" />
            </View>
            <View style={{ flex: 1, gap: 3, alignItems: 'flex-start' }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 19, color: c.textPrimary }}>{i.title}</Text>
              <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 16, color: c.textSecondary }}>{i.sub}</Text>
              <View style={{ paddingHorizontal: 9, paddingVertical: 3, borderRadius: 8, backgroundColor: MARK[scheme === 'dark' ? 'dark' : 'light'][i.tone] }}>
                <Text style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 15, color: c.textPrimary }}>{i.badge}</Text>
              </View>
            </View>
            <Pressable onPress={() => savedStore.remove(i.key)} hitSlop={10} accessibilityRole="button" accessibilityLabel="remove">
              <Svg width={22} height={22} viewBox="0 0 22 22">
                <Path d="M17.4167 19.25L11 15.5833L4.58333 19.25V4.58333C4.58333 4.0971 4.77649 3.63079 5.1203 3.28697C5.46412 2.94315 5.93044 2.75 6.41667 2.75H15.5833C16.0696 2.75 16.5359 2.94315 16.8797 3.28697C17.2235 3.63079 17.4167 4.0971 17.4167 4.58333V19.25Z" fill="#1F9D55" stroke="#1F9D55" strokeWidth={1.65} strokeLinecap="round" strokeLinejoin="round" />
              </Svg>
            </Pressable>
          </View>
        ))}
      </ScrollView>
    </View>
  );
}
