import React, { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t, Key } from '../i18n';
import { ProfileTopBar } from '../profile/ProfileParts';
import { Status, StatusKind } from '../components/Status';
import { dayLabel } from '../chat/ChatList';
import { chatStore } from '../chat/store';
import { ask } from '../chat/send';
import { scanStore, ScanTone, useScans } from './scanStore';

// Figma «5 · Сканерлеу тарихы»: сүзгі чиптері, күн бойынша топтау.
const FILTERS: { k: ScanTone | 'all'; label: Key }[] = [
  { k: 'all', label: 'scans.all' }, { k: 'halal', label: 'card.halal' }, { k: 'expired', label: 'scan.expired' }, { k: 'missing', label: 'scans.missing' },
];
const MARK: Record<ScanTone, { kind: StatusKind; label: Key }> = {
  halal: { kind: 'active', label: 'card.halal' }, soon: { kind: 'soon', label: 'status.soon' },
  expired: { kind: 'expired', label: 'status.expired' }, missing: { kind: 'none', label: 'scans.missing' },
  check: { kind: 'doubt', label: 'scan.verify' }, pork: { kind: 'haram', label: 'prod.pork' },
};

export function ScanHistory({ bottom = 32, onBack }: { bottom?: number; onBack?: () => void }) {
  const { c } = useTheme();
  const all = useScans();
  const [f, setF] = useState<ScanTone | 'all'>('all');
  const list = all.filter((x) => f === 'all' || x.tone === f);
  let day = '';
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('hist.scans')} onBack={onBack} />
      <View style={{ flexDirection: 'row', gap: 6, paddingHorizontal: 16, paddingTop: 14, paddingBottom: 6 }}>
        {FILTERS.map((x) => (
          <Pressable key={x.k} onPress={() => setF(x.k)} style={{ height: 30, paddingHorizontal: 12, borderRadius: 15, justifyContent: 'center', backgroundColor: f === x.k ? c.textPrimary : c.bgSurface }}>
            <Text style={{ ...type.labelStrong, color: f === x.k ? c.bgBase : c.textPrimary }}>{t(x.label)}</Text>
          </Pressable>
        ))}
      </View>
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: bottom }}>
        {list.length === 0 ? <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t('scans.empty')}</Text> : null}
        {list.map((x) => {
          const label = dayLabel(x.at);
          const head = label !== day;
          day = label;
          const d = new Date(x.at);
          return (
            <View key={x.code}>
              {head ? <Text style={{ ...type.labelStrong, color: c.textTertiary, paddingTop: 12, paddingBottom: 4 }}>{label}</Text> : null}
              <Pressable onPress={() => { chatStore.newChat(); scanStore.setView('camera'); router.dismissTo('/chat'); ask(x.title); }}
                style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, opacity: pressed ? 0.6 : 1 })}>
                <View style={{ flex: 1 }}>
                  <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>{x.title}</Text>
                  <Text style={{ ...type.micro, color: c.textTertiary }}>{`${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}${x.code.startsWith('brand:') ? '' : ` · ${x.code}`}`}</Text>
                </View>
                <View><Status kind={MARK[x.tone].kind} text={t(MARK[x.tone].label)} /></View>
              </Pressable>
            </View>
          );
        })}
      </ScrollView>
    </View>
  );
}
