import React from 'react';
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { useHue } from '../theme/hue';
import { Icon, IconName } from '../components/Icon';
import { t } from '../i18n';
import { dimmed } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { CATEGORIES, Category } from './filter';

const lift = { boxShadow: SHADOW.lift } as const;

/** Картаның үстіндегі дөңгелек батырма (тізім, менің орным). */
export function RoundButton({ icon, label, onPress, busy }: { icon: IconName; label: string; onPress: () => void; busy?: boolean }) {
  const { c } = useTheme();
  const hue = useHue();
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} hitSlop={6}
      style={({ pressed }) => ({ width: 48, height: 48, borderRadius: 24, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed), ...lift })}>
      <Icon name={icon} color={busy ? c.textTertiary : hue(icon, c.textPrimary)} size={24} />
    </Pressable>
  );
}

export function SearchBar({ value, onChange, onFocus, onBack }: { value: string; onChange: (s: string) => void; onFocus: () => void; onBack: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ height: 48, marginHorizontal: 16, borderRadius: 24, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', ...lift }}>
      <Pressable onPress={onBack} accessibilityRole="button" accessibilityLabel={t('map.back')} style={{ width: 46, height: 48, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="chevL" color={c.textPrimary} size={22} />
      </Pressable>
      <TextInput selectionColor={c.select} cursorColor={c.halalFg} selectionHandleColor={c.halalFg} value={value} onChangeText={onChange} onFocus={onFocus} placeholder={t('map.search')} placeholderTextColor={c.textTertiary}
        returnKeyType="search" autoCorrect={false} accessibilityLabel={t('map.search')}
        style={{ flex: 1, minWidth: 0, height: 48, paddingVertical: 0, fontFamily: type.chat.fontFamily, fontSize: 16, color: c.textPrimary, outlineStyle: 'none' } as object} />
      {value ? (
        <Pressable onPress={() => onChange('')} accessibilityRole="button" accessibilityLabel={t('map.clear')} style={{ width: 46, height: 48, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="close" color={c.textSecondary} size={20} />
        </Pressable>
      ) : <View style={{ width: 46, alignItems: 'center' }}><Icon name="search18" color={c.textTertiary} size={20} /></View>}
    </View>
  );
}

export function CategoryBar({ value, onChange }: { value: Category; onChange: (v: Category) => void }) {
  const { c } = useTheme();
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" style={{ flexGrow: 0 }} contentContainerStyle={{ gap: 8, paddingHorizontal: 16, paddingVertical: 6 }}>
      {CATEGORIES.map((k) => {
        const on = k === value;
        return (
          <Pressable key={k} onPress={() => onChange(k)} accessibilityRole="button" accessibilityState={{ selected: on }}
            style={({ pressed }) => ({ height: 36, paddingHorizontal: 14, borderRadius: 18, justifyContent: 'center', backgroundColor: on ? c.tonalBg : c.bgBase, opacity: dimmed(pressed), ...lift })}>
            <Text style={{ ...type.bodyStrong, color: on ? c.tonalFg : c.textPrimary }}>{t(`cat.${k}` as const)}</Text>
          </Pressable>
        );
      })}
    </ScrollView>
  );
}
