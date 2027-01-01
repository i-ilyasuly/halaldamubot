import React, { useEffect, useState } from 'react';
import { Alert, Image, Linking, Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useTheme } from '../../src/theme/useTheme';
import { t } from '../../src/i18n';
import { authStore, useAuth } from '../../src/auth/authStore';
import { Group, ProfileTopBar, Row, StatCard } from '../../src/profile/ProfileParts';
import { AddOrgSheet, BugReportSheet } from '../../src/profile/ProfileSheets';
import { savedStore, useSaved } from '../../src/saved/savedStore';
import { scanStore, useScans } from '../../src/scanner/scanStore';
import { chatStore, useChats } from '../../src/chat/store';
import { placesStore } from '../../src/places/store';
import { offlineStore, useOffline } from '../../src/offline';
import { ALL_KZ, prefsStore, Prefs, usePrefs } from '../../src/prefs';
import { CITIES } from '../../src/places/cities';
import { InputSheet, OptionSheet } from '../../src/components/OptionSheet';
import { type } from '../../src/theme/type';
import { haptic } from '../../src/theme/haptics';
import { HoldButton } from '../../src/components/HoldButton';
import { useTabSpace } from '../../src/components/TabBar';

const cityLabel = (area: string) => (area === ALL_KZ ? t('prof.cityAll') : area || t('prof.cityAuto'));
const BOT_URL = 'https://t.me/halaldamu_bot';

async function wipe() {
  const keys = [
    chatStore.storageKey(),
    savedStore.storageKey(),
    scanStore.storageKey(),
    'chats.v1',
    'saved.v1',
    'scans.v1',
    'prefs.v1',
  ].filter((k): k is string => Boolean(k));
  await offlineStore.remove().catch(() => {});
  await authStore.resetAll().catch(() => {});
  // Орнату нөмірі (install.v1) қалады: ол жеке дерек емес, тек күндік шекті санайды.
  await AsyncStorage.multiRemove(keys).catch(() => {});
  chatStore.clear();
  savedStore.seed([]);
  scanStore.clear();
  placesStore.set([]);
  prefsStore.reset();
}

export default function Profile() {
  const { c } = useTheme();
  const space = useTabSpace();
  const prefs = usePrefs();
  const auth = useAuth();
  const saved = useSaved();
  const scans = useScans();
  const off = useOffline();
  const { chats } = useChats();
  const [sheet, setSheet] = useState<'lang' | 'city' | 'name' | 'bug' | 'addOrg' | null>(null);
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [auth.user?.photoUrl]);

  const themes = [{ value: 'system', label: t('prof.themeVal') }, { value: 'light', label: t('prof.light') }, { value: 'dark', label: t('prof.dark') }];
  const langs = [{ value: 'kk', label: 'Қазақша' }, { value: 'ru', label: 'Русский' }];
  const name = prefs.name || auth.user?.name || t('prof.guest');
  const providerLabel = auth.user
    ? auth.user.provider === 'google'
      ? 'Google'
      : auth.user.provider === 'apple'
        ? 'Apple'
        : 'Telegram'
    : '';
  const sub = auth.user
    ? [
        providerLabel,
        auth.user.username ? `@${auth.user.username}` : auth.user.email || '',
      ].filter(Boolean).join(' · ')
    : t('prof.sub');
  const doWipe = () => {
    wipe().then(() => {
      Alert.alert(t('prof.deleted'));
      router.replace('/login');
    });
  };
  const onLogout = () => {
    Alert.alert(t('prof.logoutTitle'), t('prof.logoutAsk'), [
      { text: t('hist.cancel'), style: 'cancel' },
      {
        text: t('prof.logout'),
        style: 'destructive',
        onPress: () => {
          void authStore.logout().then(() => router.replace('/login'));
        },
      },
    ]);
  };
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('prof.title')} noBack />
      <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 20, paddingBottom: space + 24, gap: 16 }}>
        <Pressable onPress={() => setSheet('name')} accessibilityRole="button" style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 14, height: 80, margin: -8, padding: 8, borderRadius: 18, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
          <View style={{ width: 64, height: 64, borderRadius: 999, backgroundColor: c.tonalBg, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }}>
            {auth.user?.photoUrl && !imgFailed ? (
              <Image source={{ uri: auth.user.photoUrl }} style={{ width: 64, height: 64 }} onError={() => setImgFailed(true)} />
            ) : (
              <Text style={{ ...type.display, color: c.tonalFg }}>{name.slice(0, 1).toUpperCase()}</Text>
            )}
          </View>
          <View style={{ flex: 1, gap: 2 }}>
            <Text numberOfLines={1} style={{ ...type.title, color: c.textPrimary }}>{name}</Text>
            <Text numberOfLines={1} style={{ ...type.label, color: c.textSecondary }}>{sub}</Text>
          </View>
        </Pressable>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          {([
            [chats.reduce((n, ch) => n + ch.messages.filter((m) => m.role === 'user').length, 0), 'prof.statQ', () => { chatStore.setView('history'); router.navigate('/chat'); }],
            [saved.length, 'prof.statSaved', () => router.navigate('/saved')],
            [scans.length, 'prof.statScan', () => router.navigate('/scans')],
          ] as const).map(([v, k, go]) => (
            <Pressable key={k} onPress={go} accessibilityRole="button" style={{ flex: 1 }}>
              {({ pressed }) => <StatCard flex pressed={pressed} value={String(v)} label={t(k)} />}
            </Pressable>
          ))}
        </View>
        <Group title={t('prof.gApp')}>
          <Row icon="languages" tint="blue" label={t('prof.lang')} value={langs.find((x) => x.value === prefs.lang)?.label} chevron onPress={() => setSheet('lang')} />
          <Row icon="sun" tint="amber" label={t('prof.theme')} value={themes.find((x) => x.value === prefs.theme)?.label} chevron onPress={() => router.navigate('/look')} />
          <Row icon="palette" tint="pink" label={t('prof.accent')} value={t(`accent.${prefs.accent}` as const)} chevron onPress={() => router.navigate('/accent')} />
          <Row icon="map-pin" tint="red" label={t('prof.city')} value={cityLabel(prefs.area)} chevron onPress={() => setSheet('city')} />
          <Row
            icon="haptics"
            tint="violet"
            label={t('prof.haptics')}
            toggle={prefs.haptics !== false}
            onPress={() => {
              const next = prefs.haptics === false;
              prefsStore.set({ haptics: next });
              if (next) haptic.soft();
            }}
          />
          <Row icon="bell" tint="orange" label={t('prof.notif')} value={t('prof.notifVal')} chevron onPress={() => { Linking.openSettings().catch(() => {}); }} />
        </Group>
        <Group title={t('prof.gData')}>
          <Row icon="cloud-download" tint="teal" label={t('prof.offline')} value={off ? `${(off.bytes / 1024 / 1024).toFixed(1)} MB` : t('prof.noBase')} chevron onPress={() => router.navigate('/data')} />
        </Group>
        <Group title={t('prof.gAccount')}>
          <Row icon="user" tint="blue" label={t('prof.edit')} chevron onPress={() => setSheet('name')} />
          <Row icon="key-round" tint="green" label={t('prof.loginMethod')} value={providerLabel} />
          <Row icon="key-round" tint="red" danger label={t('prof.logout')} onPress={onLogout} />
        </Group>
        <Group title={t('prof.gPartner')}>
          <Row
            icon="shop-add"
            tint="green"
            label={t('prof.addOrg')}
            subtitle={t('prof.addOrgSub')}
            badge={t('prof.addOrgBadge')}
            chevron
            onPress={() => setSheet('addOrg')}
          />
        </Group>
        <Group title={t('prof.gHelp')}>
          <Row icon="guide" tint="green" label={t('prof.guide')} chevron onPress={() => router.navigate('/guide')} />
          <Row icon="circle-help" tint="violet" label={t('prof.faq')} chevron onPress={() => router.navigate('/info?page=faq')} />
          <Row icon="flag" tint="orange" label={t('prof.reportBug')} chevron onPress={() => setSheet('bug')} />
          <Row icon="send" tint="blue" label={t('prof.feedback')} value="Telegram" chevron onPress={() => { Linking.openURL(BOT_URL).catch(() => {}); }} />
          <Row icon="shield-check" tint="slate" label={t('prof.privacy')} chevron onPress={() => router.navigate('/info?page=privacy')} />
        </Group>
        <View style={{ gap: 6 }}>
          <Text style={{ ...type.labelStrong, color: c.textSecondary }}>{t('prof.gDanger')}</Text>
          <HoldButton icon="trash" label={t('prof.deleteData')} hint={t('prof.holdMore')} onDone={doWipe} />
          <Text style={{ ...type.label, color: c.textTertiary }}>{t('prof.deleteAsk')}</Text>
        </View>
        <Text style={{ textAlign: 'center', ...type.label, color: c.textTertiary }}>{t('prof.version')}</Text>
      </ScrollView>
      <OptionSheet visible={sheet === 'lang'} title={t('prof.lang')} options={langs} value={prefs.lang} onPick={(v) => prefsStore.set({ lang: v as Prefs['lang'] })} onClose={() => setSheet(null)} />
      <OptionSheet visible={sheet === 'city'} title={t('prof.city')} options={[{ value: '', label: cityLabel('') }, { value: ALL_KZ, label: cityLabel(ALL_KZ), note: t('prof.cityAllNote') }, ...CITIES.map((x) => ({ value: x, label: x }))]} value={prefs.area} onPick={(v) => prefsStore.set({ area: v, city: v === ALL_KZ ? '' : v })} onClose={() => setSheet(null)} />
      <InputSheet visible={sheet === 'name'} title={t('prof.edit')} initial={prefs.name || auth.user?.name || ''} onSave={(v) => { prefsStore.set({ name: v }); void authStore.updateName(v); }} onClose={() => setSheet(null)} />
      <BugReportSheet visible={sheet === 'bug'} onClose={() => setSheet(null)} />
      <AddOrgSheet visible={sheet === 'addOrg'} initialCity={prefs.city} onClose={() => setSheet(null)} />
    </View>
  );
}
