import React, { ComponentRef, useEffect, useRef } from 'react';
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { font } from '../theme/fonts';
import { useHue } from '../theme/hue';
import { Icon, IconName } from '../components/Icon';
import { t } from '../i18n';
import { dimmed, EASE } from '../theme/motion';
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

// Санаттар жолағы Додо қосымшасының скриншотынан өлшенді (Патша, 2026-12-28; iPhone, 402 нүкте): батырма 32, ішкі шеті 12,
// батырмалар арасы 0, жазуы 13; таңдалғаны қара таблетка, қалғаны фонсыз. Карта үстінде жазу оқылуы үшін асты — тұтас ақ жолақ.
const TAB = { h: 32, side: 12, inset: 4 } as const;
const INK = { light: { on: '#171717', text: '#171717', onText: '#ffffff' }, dark: { on: '#f2f4f3', text: '#f2f4f3', onText: '#111111' } } as const;

export function CategoryBar({ value, onChange }: { value: Category; onChange: (v: Category) => void }) {
  const { c, scheme } = useTheme();
  const ink = INK[scheme];
  const spots = useRef<Partial<Record<Category, { x: number; w: number }>>>({});
  const list = useRef<ComponentRef<typeof ScrollView>>(null);
  const x = useSharedValue(0), w = useSharedValue(0);
  // Қара таблетка таңдалған санатқа сырғып барады; ол шетте тұрса, жолақ та соған қарай жылжиды.
  const go = (k: Category, slide: boolean) => {
    const at = spots.current[k];
    if (!at) return;
    x.set(slide ? withTiming(at.x, { duration: 200, easing: EASE }) : at.x);
    w.set(slide ? withTiming(at.w, { duration: 200, easing: EASE }) : at.w);
    list.current?.scrollTo({ x: Math.max(0, at.x - 56), animated: slide });
  };
  useEffect(() => { go(value, true); }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  const pill = useAnimatedStyle(() => ({ width: w.get(), transform: [{ translateX: x.get() }] }));
  return (
    <View style={{ marginHorizontal: 16, height: TAB.h + 2 * TAB.inset, borderRadius: TAB.h / 2 + TAB.inset, backgroundColor: c.bgBase, ...lift }}>
      <View style={{ flex: 1, borderRadius: TAB.h / 2 + TAB.inset, overflow: 'hidden' }}>
        <ScrollView ref={list} horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" overScrollMode="never" contentContainerStyle={{ padding: TAB.inset }}>
          <Animated.View style={[{ position: 'absolute', left: 0, top: TAB.inset, height: TAB.h, borderRadius: TAB.h / 2, backgroundColor: ink.on }, pill]} />
          {CATEGORIES.map((k) => {
            const on = k === value;
            return (
              <Pressable key={k} onPress={() => onChange(k)} accessibilityRole="button" accessibilityState={{ selected: on }} hitSlop={{ top: 6, bottom: 6 }}
                onLayout={(e) => { const at = e.nativeEvent.layout; spots.current[k] = { x: at.x, w: at.width }; if (on) go(k, false); }}
                style={({ pressed }) => ({ height: TAB.h, paddingHorizontal: TAB.side, justifyContent: 'center', opacity: dimmed(pressed) })}>
                <Text style={{ fontFamily: font.medium, fontSize: 13, lineHeight: 18, letterSpacing: 0.25, color: on ? ink.onText : ink.text }}>{t(`cat.${k}` as const)}</Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>
    </View>
  );
}
