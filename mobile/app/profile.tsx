import React from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../src/theme/useTheme';
import { t } from '../src/i18n';
import { Group, ProfileTopBar, Row, StatCard } from '../src/profile/ProfileParts';
import { useSaved } from '../src/saved/savedStore';
import { useScans } from '../src/scanner/scanStore';
import { useChats } from '../src/chat/store';
import { type } from '../src/theme/type';

// Вебте салыстыру үшін ғана: ?part=2 — «Профиль төменгі» кадры (Figma 144:2371).
function webPart(): number {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return 1;
  return new URLSearchParams(window.location.search).get('part') === '2' ? 2 : 1;
}

export default function Profile() {
  const { c } = useTheme();
  const saved = useSaved();
  const scans = useScans();
  const { chats } = useChats();
  const part = webPart();
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('prof.title')} />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 20, paddingBottom: 32, gap: 16 }}>
        {part === 1 && (
          <>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14, height: 64 }}>
              <View style={{ width: 64, height: 64, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ ...type.display, color: c.textOnBrand }}>Қ</Text>
              </View>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={{ ...type.heading, color: c.textPrimary }}>{t('prof.name')}</Text>
                <Text style={{ ...type.label, color: c.textSecondary }}>{t('prof.sub')}</Text>
              </View>
            </View>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <StatCard value={String(chats.reduce((n, ch) => n + ch.messages.filter((m) => m.role === 'user').length, 0))} label={t('prof.statQ')} />
              <Pressable onPress={() => router.push('/saved')} accessibilityRole="button"><StatCard value={String(saved.length)} label={t('prof.statSaved')} /></Pressable>
              <Pressable onPress={() => router.push('/scans')} accessibilityRole="button"><StatCard value={String(scans.length)} label={t('prof.statScan')} /></Pressable>
            </View>
            <Group title={t('prof.gApp')}>
              <Row icon="globe" label={t('prof.lang')} value={t('prof.langVal')} chevron />
              <Row icon="sun" label={t('prof.theme')} value={t('prof.themeVal')} chevron />
              <Row icon="bell" label={t('prof.notif')} value={t('prof.notifVal')} chevron />
            </Group>
            <Group title={t('prof.gData')}>
              <Row icon="db" label={t('prof.data')} value={t('prof.dataVal')} chevron onPress={() => router.push('/data')} />
              <Row icon="download" label={t('prof.offline')} value={t('prof.offlineVal')} chevron onPress={() => router.push('/data')} />
            </Group>
          </>
        )}
        {part === 2 && (
          <>
            <Group title={t('prof.gAccount')}>
              <Row icon="user" label={t('prof.edit')} chevron />
              <Row icon="shield" label={t('prof.loginMethod')} value={t('prof.loginVal')} chevron />
            </Group>
            <Group title={t('prof.gHelp')}>
              <Row icon="help" label={t('prof.faq')} chevron />
              <Row icon="msg" label={t('prof.feedback')} chevron />
              <Row icon="shield" label={t('prof.privacy')} chevron />
            </Group>
            <Group title={t('prof.gDanger')}>
              <Row icon="trash" label={t('prof.deleteData')} danger />
              <Row icon="logout" label={t('prof.logout')} danger />
            </Group>
            <Text style={{ textAlign: 'center', ...type.label, color: c.textTertiary }}>{t('prof.version')}</Text>
          </>
        )}
      </ScrollView>
    </View>
  );
}
