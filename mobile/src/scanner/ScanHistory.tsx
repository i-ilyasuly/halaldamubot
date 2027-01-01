import React, { useState } from 'react';
import { Alert, Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t, Key } from '../i18n';
import { Icon } from '../components/Icon';
import { Tile } from '../components/Tile';
import { TOPIC_GLYPH } from '../theme/glyphs';
import { Tint, TINTS } from '../theme/tiles';
import { ProfileTopBar } from '../profile/ProfileParts';
import { Status, StatusKind } from '../components/Status';
import { dayLabel } from '../chat/ChatList';
import { chatStore } from '../chat/store';
import { ask } from '../chat/send';
import { scanStore, ScanTone, useScans } from './scanStore';

// Figma «5 · Сканерлеу тарихы»: барлық мәртебелерге сүзгі чиптері, күн бойынша топтау, жою және тазалау.
type FilterKey = 'all' | 'halal' | 'check' | 'expired' | 'pork' | 'missing';
const FILTERS: { k: FilterKey; label: Key; tint?: Tint }[] = [
  { k: 'all', label: 'scans.all' },
  { k: 'halal', label: 'card.halal', tint: 'green' },
  { k: 'check', label: 'scans.check', tint: 'amber' },
  { k: 'expired', label: 'scan.expired', tint: 'orange' },
  { k: 'pork', label: 'scans.pork', tint: 'red' },
  { k: 'missing', label: 'scans.missing', tint: 'slate' },
];
const MARK: Record<ScanTone, { kind: StatusKind; label: Key; tint: Tint }> = {
  halal: { kind: 'active', label: 'card.halal', tint: 'green' },
  soon: { kind: 'soon', label: 'status.soon', tint: 'amber' },
  expired: { kind: 'expired', label: 'status.expired', tint: 'orange' },
  missing: { kind: 'none', label: 'scans.missing', tint: 'slate' },
  check: { kind: 'doubt', label: 'scan.verify', tint: 'amber' },
  pork: { kind: 'haram', label: 'prod.pork', tint: 'red' },
};
const matchesFilter = (tone: ScanTone, f: FilterKey) =>
  f === 'all' || tone === f || (f === 'check' && tone === 'soon');

export function ScanHistory({ bottom = 32, onBack }: { bottom?: number; onBack?: () => void }) {
  const { c, scheme } = useTheme();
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
            style={({ pressed }) => ({ height: 34, paddingHorizontal: 10, borderRadius: 999, flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: pressed ? c.feedbackNegative + '24' : c.bgSurface })}>
            <Icon name="trash" color={c.feedbackNegative} size={15} />
            <Text style={{ ...type.labelStrong, color: c.feedbackNegative }}>{t('scans.clear')}</Text>
          </Pressable>
        ) : undefined}
      />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={{ flexDirection: 'row', gap: 6, paddingHorizontal: 16, paddingTop: 14, paddingBottom: 6 }}>
        {FILTERS.map((x) => {
          const active = f === x.k;
          const chipColor = x.tint ? TINTS[scheme][x.tint] : c.brandPrimary;
          return (
            <Pressable key={x.k} onPress={() => setF(x.k)}
              style={{ height: 30, paddingHorizontal: 12, borderRadius: 15, flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: active ? chipColor : c.bgSurface }}>
              {x.tint && !active ? <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: chipColor }} /> : null}
              <Text style={{ ...type.labelStrong, color: active ? '#ffffff' : c.textPrimary }}>{t(x.label)}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: bottom }}>
        {list.length === 0 ? <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t('scans.empty')}</Text> : null}
        {list.map((x) => {
          const label = dayLabel(x.at);
          const head = label !== day;
          day = label;
          const d = new Date(x.at);
          const isVisual = x.code.startsWith('brand:') || x.code.startsWith('qr:');
          const sub = isVisual ? '' : ` · ${x.code}`;
          const mark = MARK[x.tone];
          return (
            <View key={x.code}>
              {head ? <Text style={{ ...type.labelStrong, color: c.textTertiary, paddingTop: 12, paddingBottom: 4 }}>{label}</Text> : null}
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Pressable onPress={() => openChat(x.title)}
                  style={({ pressed }) => ({ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, opacity: pressed ? 0.6 : 1 })}>
                  <Tile glyph={isVisual ? TOPIC_GLYPH.camera : TOPIC_GLYPH.barcode} tint={mark.tint} size={32} icon={19} />
                  <View style={{ flex: 1 }}>
                    <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>{x.title}</Text>
                    <Text style={{ ...type.micro, color: c.textTertiary }}>{`${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}${sub}`}</Text>
                  </View>
                  <View><Status kind={mark.kind} text={t(mark.label)} /></View>
                </Pressable>
                <Pressable onPress={() => scanStore.remove(x.code)} accessibilityRole="button" accessibilityLabel={t('hist.delete')} hitSlop={8}
                  style={{ width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center' }}>
                  {({ pressed }) => <Icon name="close" color={pressed ? c.feedbackNegative : c.textSecondary} size={15} />}
                </Pressable>
              </View>
            </View>
          );
        })}
      </ScrollView>
    </View>
  );
}
