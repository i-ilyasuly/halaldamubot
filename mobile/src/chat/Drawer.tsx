import React, { useEffect, useRef } from 'react';
import { Animated, BackHandler, Easing, Pressable, ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { router } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t } from '../i18n';
import { Icon, IconName } from '../components/Icon';
import { overlayStore } from '../menu/overlayStore';
import { ChatList } from './ChatList';
import { chatStore, sortChats, useChats } from './store';

// Figma «1 · Мәзір (сол жақтан шығады)»: Halal Damu, іздеу, сақталғандар, сканерлеу тарихы, чаттар, «Жаңа чат».
export function Drawer() {
  const { c } = useTheme();
  const { width } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const { chats, currentId } = useChats();
  const w = Math.min(300, width * 0.84);
  const v = useRef(new Animated.Value(0)).current;
  const run = (to: number, done?: () => void) =>
    Animated.timing(v, { toValue: to, duration: 200, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start(done);
  const close = (then?: () => void) => run(0, () => { overlayStore.set(null); then?.(); });
  useEffect(() => {
    run(1);
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { close(); return true; });
    return () => sub.remove();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const nav = (icon: IconName, label: string, on: () => void) => (
    <Pressable onPress={() => close(on)} accessibilityRole="button"
      style={({ pressed }) => ({ height: 40, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 10, borderRadius: 10, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
      <Icon name={icon} color={c.textPrimary} size={17} />
      <Text style={{ ...type.body, color: c.textPrimary }}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={{ flex: 1 }}>
      <Animated.View style={{ position: 'absolute', inset: 0, backgroundColor: '#000', opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0, 0.45] }) }}>
        <Pressable onPress={() => close()} accessibilityLabel="close" style={{ flex: 1 }} />
      </Animated.View>
      <Animated.View style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: w, backgroundColor: c.bgSurface, paddingTop: insets.top + 12, paddingBottom: insets.bottom + 12, paddingHorizontal: 8,
        transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [-w, 0] }) }] }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 10, paddingBottom: 12 }}>
          <Text style={{ flex: 1, ...type.display, color: c.textPrimary }}>Halal Damu</Text>
          <Pressable onPress={() => close(() => { router.navigate('/chat'); chatStore.setView('history'); })} hitSlop={10} accessibilityLabel={t('hist.search')}>
            <Icon name="search18" color={c.textPrimary} />
          </Pressable>
        </View>
        {nav('bookmark', t('hist.saved'), () => router.push('/saved'))}
        {nav('tabScan', t('hist.scans'), () => router.push('/scans'))}
        <Text style={{ ...type.labelStrong, color: c.textTertiary, paddingHorizontal: 10, paddingTop: 12, paddingBottom: 4 }}>{t('hist.chats')}</Text>
        <ScrollView style={{ flex: 1 }}>
          {chats.length
            ? <ChatList chats={sortChats(chats)} active={currentId} onOpen={(id) => close(() => { router.navigate('/chat'); chatStore.open(id); })} />
            : <Text style={{ ...type.label, color: c.textTertiary, paddingHorizontal: 10, paddingTop: 8 }}>{t('hist.empty')}</Text>}
        </ScrollView>
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8, paddingTop: 10 }}>
          <Pressable onPress={() => close(() => { router.navigate('/chat'); chatStore.newChat(); })} accessibilityRole="button"
            style={({ pressed }) => ({ height: 38, borderRadius: 19, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: c.brandPrimary, transform: [{ scale: pressed ? 0.95 : 1 }] })}>
            <Icon name="pencil" color="#ffffff" size={15} />
            <Text style={{ ...type.bodyStrong, color: '#ffffff' }}>{t('hist.new')}</Text>
          </Pressable>
          <Pressable onPress={() => close(() => router.push('/profile'))} accessibilityRole="button" accessibilityLabel={t('prof.title')}
            style={{ width: 36, height: 36, borderRadius: 18, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="user" color="#ffffff" size={17} />
          </Pressable>
        </View>
      </Animated.View>
    </View>
  );
}
