import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../theme/useTheme';
import { useTopInset } from '../theme/useTopInset';
import { font } from '../theme/fonts';
import { Icon, IconName } from '../components/Icon';
import { t } from '../i18n';

export function goBack() {
  if (router.canGoBack()) router.back();
  else router.replace('/chat');
}

// Жоғарғы жолақ: «Артқа» түймесі (40×40) + тақырып. Figma: x16, y = inset+8.
export function ProfileTopBar({ title }: { title: string }) {
  const { c } = useTheme();
  const top = useTopInset();
  return (
    <View style={{ paddingTop: top + 8, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', height: top + 48 }}>
      <Pressable
        onPress={goBack}
        accessibilityRole="button"
        accessibilityLabel={t('prof.back')}
        style={{ width: 40, height: 40, borderRadius: 999, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}
      >
        <Icon name="chevL20" color={c.textPrimary} />
      </Pressable>
      <Text style={{ marginLeft: 12, fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>{title}</Text>
    </View>
  );
}

export function StatCard({ value, label, flex }: { value: string; label: string; flex?: boolean }) {
  const { c } = useTheme();
  return (
    <View style={{ flex: flex ? 1 : undefined, width: flex ? undefined : 115, height: 68, borderRadius: 14, backgroundColor: c.bgSurface, paddingVertical: 12, paddingHorizontal: 14, gap: 2 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>{value}</Text>
      <Text style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>{label}</Text>
    </View>
  );
}

export function Group({ title, children }: { title: string; children: React.ReactNode }) {
  const { c } = useTheme();
  const items = React.Children.toArray(children);
  return (
    <View style={{ gap: 6 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>{title}</Text>
      <View style={{ borderRadius: 14, backgroundColor: c.bgSurface, overflow: 'hidden' }}>
        {items.map((it, i) => (
          <React.Fragment key={i}>
            {i > 0 && <View style={{ height: 1, backgroundColor: c.borderDefault }} />}
            {it}
          </React.Fragment>
        ))}
      </View>
    </View>
  );
}

export function Toggle({ on }: { on: boolean }) {
  const { c } = useTheme();
  return (
    <View style={{ width: 46, height: 26, borderRadius: 999, padding: 3, backgroundColor: on ? c.brandPrimary : c.borderStrong, alignItems: on ? 'flex-end' : 'flex-start', justifyContent: 'center' }}>
      <View style={{ width: 20, height: 20, borderRadius: 999, backgroundColor: '#ffffff' }} />
    </View>
  );
}

export function Row({ icon, label, value, chevron, danger, toggle, onPress }: {
  icon: IconName; label: string; value?: string; chevron?: boolean; danger?: boolean; toggle?: boolean; onPress?: () => void;
}) {
  const { c } = useTheme();
  const ic = danger ? c.feedbackNegative : c.textSecondary;
  const hasToggle = toggle !== undefined;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      style={{ minHeight: hasToggle ? 52 : 48, paddingVertical: 13, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 12 }}
    >
      <Icon name={icon} color={ic} />
      <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: danger ? c.feedbackNegative : c.textPrimary }}>{label}</Text>
      {value ? <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{value}</Text> : null}
      {hasToggle ? <Toggle on={toggle!} /> : null}
      {chevron ? <Icon name="chevR" color={c.textTertiary} /> : null}
    </Pressable>
  );
}
