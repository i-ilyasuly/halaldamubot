import React, { useEffect, useRef } from 'react';
import { Animated, BackHandler, Easing, Pressable, ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { router } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { font } from '../theme/fonts';
import { dimmed } from '../theme/motion';
import { t } from '../i18n';
import { Icon } from '../components/Icon';
import { RowTile } from '../components/Tile';
import type { RowIcon } from '../theme/glyphs';
import type { Tint } from '../theme/tiles';
import { overlayStore } from '../menu/overlayStore';
import { ChatList } from './ChatList';
import { chatStore, sortChats, useChats } from './store';

// Figma «1 · Мәзір (сол жақтан шығады)»: Halal Damu, іздеу, сақталғандар, сканерлеу тарихы, чаттар, «Жаңа чат».
export function Drawer() {
  const { c } = useTheme();
  const { width } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const { chats, currentId } = useChats();
  const w = Math.min(330, width * 0.82);
  const v = useRef(new Animated.Value(0)).current;
  const run = (to: number, done?: () => void) =>
    Animated.timing(v, { toValue: to, duration: 200, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start(done);
  const close = (then?: () => void) => run(0, () => { overlayStore.set(null); then?.(); });
  useEffect(() => {
    run(1);
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { close(); return true; });
    return () => sub.remove();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const nav = (icon: RowIcon, tint: Tint, label: string, on: () => void) => (
    <Pressable onPress={() => close(on)} accessibilityRole="button"
      style={({ pressed }) => ({ height: 50, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
      <RowTile icon={icon} tint={tint} />
      <Text style={{ ...type.menu, color: c.textPrimary }}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={{ flex: 1 }}>
      <Animated.View style={{ position: 'absolute', inset: 0, backgroundColor: '#000', opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0, 0.45] }) }}>
        <Pressable onPress={() => close()} accessibilityLabel="close" style={{ flex: 1 }} />
      </Animated.View>
      <Animated.View style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: w, backgroundColor: c.bgSurface, paddingTop: insets.top + 14, paddingBottom: insets.bottom + 14, paddingHorizontal: 12,
        transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [-w, 0] }) }] }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: 14, paddingBottom: 18 }}>
          <Text style={{ flex: 1, fontFamily: font.semibold, fontSize: 24, lineHeight: 30, color: c.textPrimary }}>Halal Damu</Text>
          <Pressable onPress={() => close(() => { router.navigate('/chat'); chatStore.setView('history'); })} accessibilityRole="button" accessibilityLabel={t('hist.search')}
            style={({ pressed }) => ({ width: 44, height: 44, borderRadius: 22, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center', backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
            <Icon name="search18" color={c.textPrimary} size={22} />
          </Pressable>
        </View>
        {nav('bookmark', 'amber', t('hist.saved'), () => router.push('/saved'))}
        {nav('scan-line', 'teal', t('hist.scans'), () => router.push('/scans'))}
        <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 20, color: c.textSecondary, paddingHorizontal: 14, paddingTop: 22, paddingBottom: 8 }}>{t('hist.chats')}</Text>
        <ScrollView style={{ flex: 1 }} showsVerticalScrollIndicator={false}>
          {chats.length
            ? <ChatList chats={sortChats(chats)} active={currentId} onOpen={(id) => close(() => { router.navigate('/chat'); chatStore.open(id); })} />
            : <Text style={{ ...type.chat, color: c.textTertiary, paddingHorizontal: 14, paddingTop: 8 }}>{t('hist.empty')}</Text>}
        </ScrollView>
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8, paddingTop: 12 }}>
          <Pressable onPress={() => close(() => { router.navigate('/chat'); chatStore.newChat(); })} accessibilityRole="button"
            style={({ pressed }) => ({ height: 50, borderRadius: 25, paddingHorizontal: 22, flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: c.tonalBg, opacity: dimmed(pressed) })}>
            <Icon name="newchat" color={c.tonalFg} size={21} />
            <Text style={{ fontFamily: font.semibold, fontSize: 16, color: c.tonalFg }}>{t('hist.new')}</Text>
          </Pressable>
          <Pressable onPress={() => close(() => router.navigate('/profile'))} accessibilityRole="button" accessibilityLabel={t('prof.title')}
            style={{ width: 50, height: 50, borderRadius: 25, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="user" color={c.textPrimary} size={23} />
          </Pressable>
        </View>
      </Animated.View>
    </View>
  );
}
