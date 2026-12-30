import React, { useState } from 'react';
import { Alert, Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t, Key } from '../i18n';
import { Icon } from '../components/Icon';
import { ProfileTopBar } from '../profile/ProfileParts';
import { Status, StatusKind } from '../components/Status';
import { dayLabel } from '../chat/ChatList';
import { chatStore } from '../chat/store';
import { ask } from '../chat/send';
import { scanStore, ScanTone, useScans } from './scanStore';

// Figma «5 · Сканерлеу тарихы»: барлық мәртебелерге сүзгі чиптері, күн бойынша топтау, жою және тазалау.
type FilterKey = 'all' | 'halal' | 'check' | 'expired' | 'pork' | 'missing';
const FILTERS: { k: FilterKey; label: Key }[] = [
  { k: 'all', label: 'scans.all' },
  { k: 'halal', label: 'card.halal' },
  { k: 'check', label: 'scans.check' },
  { k: 'expired', label: 'scan.expired' },
  { k: 'pork', label: 'scans.pork' },
  { k: 'missing', label: 'scans.missing' },
];
const MARK: Record<ScanTone, { kind: StatusKind; label: Key }> = {
  halal: { kind: 'active', label: 'card.halal' }, soon: { kind: 'soon', label: 'status.soon' },
  expired: { kind: 'expired', label: 'status.expired' }, missing: { kind: 'none', label: 'scans.missing' },
  check: { kind: 'doubt', label: 'scan.verify' }, pork: { kind: 'haram', label: 'prod.pork' },
};
const matchesFilter = (tone: ScanTone, f: FilterKey) =>
  f === 'all' || tone === f || (f === 'check' && tone === 'soon');

export function ScanHistory({ bottom = 32, onBack }: { bottom?: number; onBack?: () => void }) {
  const { c } = useTheme();
  const all = useScans();
  const [f, setF] = useState<FilterKey>('all');
  const list = all.filter((x) => matchesFilter(x.tone, f));
  const askClear = () => Alert.alert(t('scans.clearTitle'), t('scans.clearAsk'), [
    { text: t('hist.cancel'), style: 'cancel' },
    { text: t('scans.clear'), style: 'destructive', onPress: () => scanStore.clear() },
  ]);
  const openChat = (title: string) => {
    chatStore.newChat();
    scanStore.setView('camera');
    if (onBack) router.navigate('/chat'); else router.dismissTo('/chat');
    ask(title);
  };
  let day = '';
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar
        title={t('hist.scans')}
        onBack={onBack}
        right={all.length ? (
          <Pressable onPress={askClear} accessibilityRole="button" accessibilityLabel={t('scans.clear')} hitSlop={8}
            style={({ pressed }) => ({ height: 34, paddingHorizontal: 10, borderRadius: 999, flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: pressed ? c.borderDefault : c.bgSurface })}>
            <Icon name="trash" color={c.textSecondary} size={15} />
            <Text style={{ ...type.labelStrong, color: c.textSecondary }}>{t('scans.clear')}</Text>
          </Pressable>
        ) : undefined}
      />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={{ flexDirection: 'row', gap: 6, paddingHorizontal: 16, paddingTop: 14, paddingBottom: 6 }}>
        {FILTERS.map((x) => (
          <Pressable key={x.k} onPress={() => setF(x.k)} style={{ height: 30, paddingHorizontal: 12, borderRadius: 15, justifyContent: 'center', backgroundColor: f === x.k ? c.textPrimary : c.bgSurface }}>
            <Text style={{ ...type.labelStrong, color: f === x.k ? c.bgBase : c.textPrimary }}>{t(x.label)}</Text>
          </Pressable>
        ))}
      </ScrollView>
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: bottom }}>
        {list.length === 0 ? <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t('scans.empty')}</Text> : null}
        {list.map((x) => {
          const label = dayLabel(x.at);
          const head = label !== day;
          day = label;
          const d = new Date(x.at);
          const sub = x.code.startsWith('brand:') || x.code.startsWith('qr:') ? '' : ` · ${x.code}`;
          return (
            <View key={x.code}>
              {head ? <Text style={{ ...type.labelStrong, color: c.textTertiary, paddingTop: 12, paddingBottom: 4 }}>{label}</Text> : null}
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Pressable onPress={() => openChat(x.title)}
                  style={({ pressed }) => ({ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, opacity: pressed ? 0.6 : 1 })}>
                  <View style={{ flex: 1 }}>
                    <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>{x.title}</Text>
                    <Text style={{ ...type.micro, color: c.textTertiary }}>{`${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}${sub}`}</Text>
                  </View>
                  <View><Status kind={MARK[x.tone].kind} text={t(MARK[x.tone].label)} /></View>
                </Pressable>
                <Pressable onPress={() => scanStore.remove(x.code)} accessibilityRole="button" accessibilityLabel={t('hist.delete')} hitSlop={8}
                  style={({ pressed }) => ({ width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.5 : 0.7 })}>
                  <Icon name="close" color={c.textTertiary} size={15} />
                </Pressable>
              </View>
            </View>
          );
        })}
      </ScrollView>
    </View>
  );
}
