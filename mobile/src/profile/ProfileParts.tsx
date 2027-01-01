import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useTheme } from '../theme/useTheme';
import { useTopInset } from '../theme/useTopInset';
import { Icon, IconName } from '../components/Icon';
import { RowTile } from '../components/Tile';
import type { RowIcon } from '../theme/glyphs';
import { TileTint, Tint, TINTS } from '../theme/tiles';
import { t } from '../i18n';
import { type } from '../theme/type';

export function goBack() {
  if (router.canGoBack()) router.back();
  else router.replace('/chat');
}

// Жоғарғы жолақ: «Артқа» түймесі (40×40) + тақырып. Figma: x16, y = inset+8.
export function ProfileTopBar({ title, onBack, noBack, right }: { title: string; onBack?: () => void; noBack?: boolean; right?: React.ReactNode }) {
  const { c } = useTheme();
  const top = useTopInset();
  return (
    <View style={{ paddingTop: top + 8, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', height: top + 48 }}>
      {noBack ? null : (
        <Pressable
          onPress={onBack ?? goBack}
          accessibilityRole="button"
          accessibilityLabel={t('prof.back')}
          hitSlop={8}
          style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 999, backgroundColor: pressed ? c.borderDefault : c.bgSurface, alignItems: 'center', justifyContent: 'center' })}
        >
          <Icon name="chevL20" color={c.textPrimary} />
        </Pressable>
      )}
      <Text style={{ flex: 1, marginLeft: noBack ? 0 : 12, ...type.title, color: c.textPrimary }}>{title}</Text>
      {right}
    </View>
  );
}

export function StatCard({ value, label, flex, pressed, icon, tint }: { value: string; label: string; flex?: boolean; pressed?: boolean; icon?: IconName; tint?: Tint }) {
  const { c, scheme } = useTheme();
  return (
    <View style={{ flex: flex ? 1 : undefined, width: flex ? undefined : 115, height: icon ? 108 : 68, borderRadius: icon ? 18 : 14, backgroundColor: pressed ? c.borderDefault : c.bgSurface, paddingVertical: 12, paddingHorizontal: 14, gap: 2 }}>
      {icon ? <View style={{ flex: 1 }}><Icon name={icon} color={TINTS[scheme][tint ?? 'green']} size={26} /></View> : null}
      <Text style={{ ...type.title, color: c.textPrimary }}>{value}</Text>
      <Text numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.8} style={{ ...type.label, color: c.textSecondary }}>{label}</Text>
    </View>
  );
}

export function Group({ title, children }: { title: string; children: React.ReactNode }) {
  const { c } = useTheme();
  const items = React.Children.toArray(children);
  return (
    <View style={{ gap: 6 }}>
      <Text style={{ ...type.labelStrong, color: c.textSecondary }}>{title}</Text>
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
      <View style={{ width: 20, height: 20, borderRadius: 999, backgroundColor: on ? c.textOnBrand : '#ffffff' }} />
    </View>
  );
}

export function Row({ icon, tint, label, subtitle, badge, value, chevron, danger, toggle, onPress }: {
  icon: RowIcon; tint: TileTint; label: string; subtitle?: string; badge?: string; value?: string; chevron?: boolean; danger?: boolean; toggle?: boolean; onPress?: () => void;
}) {
  const { c } = useTheme();
  const hasToggle = toggle !== undefined;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      disabled={!onPress}
      // Басқан сәтте қатар қараяды да, саусақтан толқын жайылады: басылғаны сезіледі (Патша, 2026-12-29).
      android_ripple={{ color: c.borderStrong }}
      style={({ pressed }) => ({ minHeight: subtitle ? 60 : 50, paddingVertical: subtitle ? 10 : 8, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: pressed ? c.borderDefault : 'transparent' })}
    >
      <RowTile icon={icon} tint={tint} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ ...type.body, color: danger ? c.feedbackNegative : c.textPrimary }}>{label}</Text>
        {subtitle ? <Text numberOfLines={2} style={{ ...type.label, color: c.textSecondary }}>{subtitle}</Text> : null}
      </View>
      {badge ? (
        <View style={{ paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, backgroundColor: c.brandSoft }}>
          <Text style={{ ...type.micro, fontWeight: '600', color: c.brandSoftFg }}>{badge}</Text>
        </View>
      ) : null}
      {value ? <Text style={{ ...type.label, color: c.textSecondary }}>{value}</Text> : null}
      {hasToggle ? <Toggle on={toggle!} /> : null}
      {chevron ? <Icon name="chevR" color={c.textTertiary} /> : null}
    </Pressable>
  );
}
