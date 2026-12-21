import React, { useRef } from 'react';
import { Alert, Platform, Pressable, Text, View } from 'react-native';
import { captureRef } from 'react-native-view-shot';
import * as Sharing from 'expo-sharing';
import * as MediaLibrary from 'expo-media-library';
import { router } from 'expo-router';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';
import { font } from '../src/theme/fonts';
import { Icon, IconName } from '../src/components/Icon';
import { ShareCard } from '../src/share/ShareCard';
import { shareStore, ShareData } from '../src/share/shareStore';
import { goBack } from '../src/profile/ProfileParts';
import { t } from '../src/i18n';

const DEMO: ShareData = { tone: 'halal', title: 'Рахат шоколады', sub: 'Өнім · «Рахат» АҚ', date: '20.12.2026', lines: [{ label: 'Сертификат:', value: '№ 0451-KZ' }, { label: 'Жарамдылығы:', value: '31.12.2027 дейін' }, { label: 'Өндіруші:', value: '«Рахат» АҚ, Алматы' }] };

// Figma «Бөлісу экраны»: алдын ала көрініс 0.62 масштабта, төменде қолданбалар және «Суретті сақтау».
export default function ShareScreen() {
  const { c } = useTheme();
  const top = useTopInset();
  const data = shareStore.get() ?? (Platform.OS === 'web' ? DEMO : null);
  const shot = useRef<any>(null);
  if (!data) { goBack(); return null; }

  const render = async () => captureRef(shot, { format: 'png', quality: 1, result: 'tmpfile' });
  const send = async () => {
    try {
      const uri = await render();
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri, { mimeType: 'image/png' });
    } catch { Alert.alert(t('chat.error')); }
  };
  const save = async () => {
    try {
      const p = await MediaLibrary.requestPermissionsAsync(true);
      if (!p.granted) return;
      await MediaLibrary.saveToLibraryAsync(await render());
      Alert.alert(t('share.saved'));
    } catch { Alert.alert(t('chat.error')); }
  };
  const apps: { icon: IconName; label: string }[] = [
    { icon: 'tgsend', label: t('share.telegram') }, { icon: 'wabubble', label: t('share.whatsapp') }, { icon: 'dots', label: t('share.other') },
  ];
  const chipBg = c.bgSurface === '#f5f5f7' ? '#f3f3f5' : '#1c1c1e';
  const dark = c.bgBase !== '#ffffff';
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <Pressable onPress={goBack} accessibilityRole="button" style={{ position: 'absolute', left: 20, top: top + 10, width: 40, height: 40, borderRadius: 20, backgroundColor: chipBg, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="close" color={c.textPrimary} />
      </Pressable>
      <Text style={{ position: 'absolute', left: 0, right: 0, top: top + 20, textAlign: 'center', fontFamily: font.semibold, fontSize: 18, lineHeight: 22, color: c.textPrimary }}>{t('share.title')}</Text>
      <View style={{ position: 'absolute', left: 29.1, top: top + 76, borderRadius: 22.32, boxShadow: '0px 12px 30px rgba(0,0,0,0.25)' } as never}>
        <ShareCard d={data} s={0.62} />
      </View>
      <Text style={{ position: 'absolute', left: 21, right: 21, top: top + 563.2, textAlign: 'center', fontFamily: font.regular, fontSize: 13, lineHeight: 16, color: c.textSecondary }}>{t('share.ready')}</Text>
      <View style={{ position: 'absolute', left: 0, right: 0, top: top + 599.2, flexDirection: 'row', justifyContent: 'center', gap: 22 }}>
        {apps.map((a) => (
          <Pressable key={a.label} onPress={send} style={{ alignItems: 'center', gap: 6 }}>
            <View style={{ width: 56, height: 56, borderRadius: 28, backgroundColor: chipBg, alignItems: 'center', justifyContent: 'center' }}>
              <Icon name={a.icon} color={c.textPrimary} />
            </View>
            <Text style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 15, color: c.textSecondary }}>{a.label}</Text>
          </Pressable>
        ))}
      </View>
      <Pressable onPress={save} accessibilityRole="button" style={{ position: 'absolute', left: 20, right: 20, top: top + 680, height: 54, borderRadius: 18, backgroundColor: dark ? '#f5f5f7' : '#111111', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
        <Icon name="save" color={dark ? '#111111' : '#ffffff'} />
        <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 19, color: dark ? '#111111' : '#ffffff' }}>{t('share.save')}</Text>
      </Pressable>
      {/* Жасырын толық өлшемді карточка — суретке түсіру үшін (540×760) */}
      {Platform.OS !== 'web' ? (
        <View pointerEvents="none" style={{ position: 'absolute', left: -2000, top: 0 }}>
          <View ref={shot} collapsable={false}><ShareCard d={data} s={1} /></View>
        </View>
      ) : null}
    </View>
  );
}
