import React, { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../src/theme/useTheme';
import { type } from '../src/theme/type';
import { t, Key } from '../src/i18n';
import { ProfileTopBar } from '../src/profile/ProfileParts';
import { toneColors, Tone } from '../src/components/AnswerCard';
import { dayLabel } from '../src/chat/ChatList';
import { chatStore } from '../src/chat/store';
import { ask } from '../src/chat/send';
import { ScanTone, useScans } from '../src/scanner/scanStore';

// Figma «5 · Сканерлеу тарихы»: сүзгі чиптері, күн бойынша топтау.
const FILTERS: { k: ScanTone | 'all'; label: Key }[] = [
  { k: 'all', label: 'scans.all' }, { k: 'halal', label: 'card.halal' }, { k: 'expired', label: 'scan.expired' }, { k: 'missing', label: 'scans.missing' },
];
const TONE: Record<ScanTone, { tone: Tone; label: Key }> = {
  halal: { tone: 'halal', label: 'card.halal' }, soon: { tone: 'warn', label: 'scan.soon' },
  expired: { tone: 'expired', label: 'scan.expired' }, missing: { tone: 'unknown', label: 'scans.missing' },
};

export default function Scans() {
  const { c } = useTheme();
  const all = useScans();
  const [f, setF] = useState<ScanTone | 'all'>('all');
  const list = all.filter((x) => f === 'all' || x.tone === f);
  let day = '';
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('hist.scans')} />
      <View style={{ flexDirection: 'row', gap: 6, paddingHorizontal: 16, paddingTop: 14, paddingBottom: 6 }}>
        {FILTERS.map((x) => (
          <Pressable key={x.k} onPress={() => setF(x.k)} style={{ height: 30, paddingHorizontal: 12, borderRadius: 15, justifyContent: 'center', backgroundColor: f === x.k ? c.textPrimary : c.bgSurface }}>
            <Text style={{ ...type.labelStrong, color: f === x.k ? c.bgBase : c.textPrimary }}>{t(x.label)}</Text>
          </Pressable>
        ))}
      </View>
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: 32 }}>
        {list.length === 0 ? <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t('scans.empty')}</Text> : null}
        {list.map((x) => {
          const label = dayLabel(x.at);
          const head = label !== day;
          day = label;
          const { bg, fg } = toneColors(c, TONE[x.tone].tone);
          const d = new Date(x.at);
          return (
            <View key={x.code}>
              {head ? <Text style={{ ...type.labelStrong, color: c.textTertiary, paddingTop: 12, paddingBottom: 4 }}>{label}</Text> : null}
              <Pressable onPress={() => { chatStore.newChat(); router.dismissTo('/chat'); ask(x.title); }}
                style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, opacity: pressed ? 0.6 : 1 })}>
                <View style={{ flex: 1 }}>
                  <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>{x.title}</Text>
                  <Text style={{ ...type.micro, color: c.textTertiary }}>{`${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')} · ${x.code}`}</Text>
                </View>
                <View style={{ paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8, backgroundColor: bg }}>
                  <Text style={{ ...type.labelStrong, color: fg }}>{t(TONE[x.tone].label)}</Text>
                </View>
              </Pressable>
            </View>
          );
        })}
      </ScrollView>
    </View>
  );
}
