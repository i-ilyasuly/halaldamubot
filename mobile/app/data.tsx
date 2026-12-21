import React from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useTheme } from '../src/theme/useTheme';
import { font } from '../src/theme/fonts';
import { Icon } from '../src/components/Icon';
import { t } from '../src/i18n';
import { Group, ProfileTopBar, Row, StatCard } from '../src/profile/ProfileParts';

export default function DataScreen() {
  const { c } = useTheme();
  const [auto, setAuto] = React.useState(true);
  const [wifi, setWifi] = React.useState(false);
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('data.title')} />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 20, paddingBottom: 32, gap: 16 }}>
        <View style={{ borderRadius: 18, backgroundColor: c.halalBg, padding: 16, gap: 8 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, height: 32 }}>
            <View style={{ width: 32, height: 32, borderRadius: 999, backgroundColor: c.halalFg, alignItems: 'center', justifyContent: 'center' }}>
              <Icon name="check18" color={c.halalBg} />
            </View>
            <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: c.halalFg }}>{t('data.fresh')}</Text>
          </View>
          <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.halalFg }}>{t('data.last')}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.halalFg }}>{t('data.source')}</Text>
        </View>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <StatCard flex value="4 223" label={t('data.companies')} />
          <StatCard flex value="230" label={t('data.additives')} />
        </View>
        <Group title={t('data.gUpdate')}>
          <Row icon="refresh" label={t('data.auto')} toggle={auto} onPress={() => setAuto(!auto)} />
          <Row icon="clock" label={t('data.time')} value={t('data.timeVal')} chevron />
          <Row icon="download" label={t('data.wifi')} toggle={wifi} onPress={() => setWifi(!wifi)} />
        </Group>
        <Group title={t('data.gOffline')}>
          <Row icon="download" label={t('data.download')} value={t('prof.offlineVal')} chevron />
          <Row icon="trash" label={t('data.remove')} danger />
        </Group>
        <Pressable accessibilityRole="button" style={{ height: 48, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: c.textOnBrand }}>{t('data.now')}</Text>
        </Pressable>
      </ScrollView>
    </View>
  );
}
