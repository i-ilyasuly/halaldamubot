import React, { useEffect, useState } from 'react';
import { Pressable, Text, TextInput, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { font } from '../theme/fonts';
import { useHue } from '../theme/hue';
import { Icon, IconName } from '../components/Icon';
import { t } from '../i18n';
import { dimmed, EASE } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { STATUS } from '../theme/status';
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

/** Картаны жақындататын және алыстататын батырмалар (Патша, 2026-12-29). */
export function ZoomButtons({ onZoom }: { onZoom: (by: number) => void }) {
  const { c } = useTheme();
  const hue = useHue();
  return (
    <View style={{ width: 48, borderRadius: 24, backgroundColor: c.bgBase, overflow: 'visible', ...lift }}>
      {([['zoomin', 1, 'map.in'], ['zoomout', -1, 'map.out']] as const).map(([icon, by, label]) => (
        <Pressable key={icon} onPress={() => onZoom(by)} accessibilityRole="button" accessibilityLabel={t(label)}
          style={({ pressed }) => ({ height: 46, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}>
          <Icon name={icon} color={hue(icon, c.textPrimary)} size={24} />
        </Pressable>
      ))}
    </View>
  );
}

/** Солтүстікке түзететін шағын компас: карта бұрылғанда ғана көрінеді. */
export function CompassButton({ heading, onPress }: { heading: number; onPress: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={t('map.north')} hitSlop={6}
      style={({ pressed }) => ({ width: 48, height: 48, borderRadius: 24, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed), ...lift })}>
      <View style={{ transform: [{ rotate: `${-heading}deg` }] }}>
        <Icon name="compass" color={c.textPrimary} size={22} />
      </View>
    </Pressable>
  );
}

/** Картаның үстіндегі ықшам таблетка-батырма («Тек белсенді», «Осы аймақтан іздеу», сұрыптау). */
export function MapPill({ label, active, icon, onPress }: { label: string; active?: boolean; icon?: IconName; onPress: () => void }) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityState={active === undefined ? undefined : { selected: active }} hitSlop={4}
      style={({ pressed }) => ({
        height: 32, paddingHorizontal: 12, borderRadius: 999, flexDirection: 'row', alignItems: 'center', gap: 5,
        backgroundColor: active ? green.bg : c.bgBase, opacity: dimmed(pressed), ...lift,
      })}>
      {icon ? <Icon name={icon} color={active ? green.fg : c.textSecondary} size={14} /> : null}
      <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 12.5, lineHeight: 16, color: active ? green.fg : c.textPrimary }}>{label}</Text>
    </Pressable>
  );
}

export function SearchBar({ value, badge, onBadgePress, onChange, onFocus, onBack }: { value: string; badge?: string; onBadgePress?: () => void; onChange: (s: string) => void; onFocus: () => void; onBack: () => void }) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  return (
    <View style={{ height: 48, marginHorizontal: 16, borderRadius: 24, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', paddingRight: value ? 0 : 12, gap: 4, ...lift }}>
      <Pressable onPress={onBack} accessibilityRole="button" accessibilityLabel={t('map.back')} style={{ width: 46, height: 48, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="chevL" color={c.textPrimary} size={22} />
      </Pressable>
      <TextInput selectionColor={c.select} cursorColor={green.fg} selectionHandleColor={green.fg} value={value} onChangeText={onChange} onFocus={onFocus} placeholder={t('map.search')} placeholderTextColor={c.textTertiary}
        returnKeyType="search" autoCorrect={false} accessibilityLabel={t('map.search')}
        style={{ flex: 1, minWidth: 0, height: 48, paddingVertical: 0, fontFamily: type.chat.fontFamily, fontSize: 15, color: c.textPrimary, outlineStyle: 'none' } as object} />
      {value ? (
        <Pressable onPress={() => onChange('')} accessibilityRole="button" accessibilityLabel={t('map.clear')} style={{ width: 46, height: 48, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="close" color={c.textSecondary} size={20} />
        </Pressable>
      ) : (
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          {badge ? (
            <Pressable onPress={onBadgePress} disabled={!onBadgePress} accessibilityRole="button" accessibilityLabel={t('prof.city')} hitSlop={6}
              style={({ pressed }) => ({ height: 28, paddingHorizontal: 10, borderRadius: 999, backgroundColor: c.bgSurface, flexDirection: 'row', alignItems: 'center', gap: 3, maxWidth: 148, opacity: dimmed(pressed) })}>
              <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>{badge}</Text>
              {onBadgePress ? <Text style={{ fontFamily: font.medium, fontSize: 10, lineHeight: 14, color: c.textTertiary }}>▾</Text> : null}
            </Pressable>
          ) : null}
          <Icon name="search18" color={green.fg} size={19} />
        </View>
      )}
    </View>
  );
}

// 1-нұсқа «Халал жасыл (Тоналды)» (Патша таңдады, 2026-12-29): қысқа атаулардың бәрі 1 экранға сыяды,
// белсенді таблетка — «Белсенді» мәртебесінің жасыл түсі, ауысқанда сырғып өтеді.
const TAB = { h: 32, inset: 4 } as const;

export function CategoryBar({ value, onChange }: { value: Category; onChange: (v: Category) => void }) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  const [w, setW] = useState(0);
  const cell = Math.max(0, (w - 2 * TAB.inset) / CATEGORIES.length);
  const idx = Math.max(0, CATEGORIES.indexOf(value));
  const x = useSharedValue(-1);
  useEffect(() => {
    if (!cell) return;
    x.set(x.get() < 0 ? idx * cell : withTiming(idx * cell, { duration: 200, easing: EASE }));
  }, [cell, idx, x]);
  const pill = useAnimatedStyle(() => ({ width: cell, transform: [{ translateX: Math.max(0, x.get()) }] }));
  return (
    <View
      onLayout={(e) => setW(e.nativeEvent.layout.width)}
      style={{ marginHorizontal: 16, height: TAB.h + 2 * TAB.inset, borderRadius: TAB.h / 2 + TAB.inset, backgroundColor: c.bgBase, padding: TAB.inset, flexDirection: 'row', ...lift }}
    >
      {cell > 0 ? (
        <Animated.View style={[{ position: 'absolute', left: TAB.inset, top: TAB.inset, height: TAB.h, borderRadius: TAB.h / 2, backgroundColor: green.bg }, pill]} />
      ) : null}
      {CATEGORIES.map((k) => {
        const on = k === value;
        return (
          <Pressable key={k} onPress={() => onChange(k)} accessibilityRole="button" accessibilityState={{ selected: on }} hitSlop={{ top: 6, bottom: 6 }}
            style={({ pressed }) => ({ flex: 1, height: TAB.h, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}>
            <Text numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.85} style={{ fontFamily: font.medium, fontSize: 12.5, lineHeight: 16, letterSpacing: 0.1, color: on ? green.fg : c.textSecondary }}>{t(`cat.${k}` as const)}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
