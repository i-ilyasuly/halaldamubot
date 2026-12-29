import React from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { useTheme } from '../src/theme/useTheme';
import { ProfileTopBar } from '../src/profile/ProfileParts';
import { t, Key } from '../src/i18n';
import { type } from '../src/theme/type';

const PAGES: Record<string, { title: Key; blocks: [Key, Key][] }> = {
  faq: { title: 'prof.faq', blocks: [['faq.q1', 'faq.a1'], ['faq.q2', 'faq.a2'], ['faq.q3', 'faq.a3'], ['faq.q4', 'faq.a4']] },
  privacy: { title: 'prof.privacy', blocks: [['pv.q1', 'pv.a1'], ['pv.q2', 'pv.a2'], ['pv.q3', 'pv.a3'], ['pv.q4', 'pv.a4']] },
  terms: { title: 'terms.title', blocks: [['terms.q1', 'terms.a1'], ['terms.q2', 'terms.a2'], ['terms.q3', 'terms.a3']] },
};

export default function Info() {
  const { c } = useTheme();
  const { page } = useLocalSearchParams<{ page?: string }>();
  const p = PAGES[page ?? ''] ?? PAGES.faq;
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t(p.title)} />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 20, paddingBottom: 40, gap: 12 }}>
        {p.blocks.map(([q, a]) => (
          <View key={q} style={{ borderRadius: 16, backgroundColor: c.bgSurface, padding: 16, gap: 8 }}>
            <Text style={{ ...type.chatStrong, color: c.textPrimary }}>{t(q)}</Text>
            <Text style={{ ...type.chat, color: c.textSecondary }}>{t(a)}</Text>
          </View>
        ))}
      </ScrollView>
    </View>
  );
}
