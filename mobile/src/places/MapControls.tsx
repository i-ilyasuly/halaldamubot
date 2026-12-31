import React, { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native';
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

const HOLD_DELAY = 160; // басып тұру басталатын кідіріс, мс

/** Картаны жақындататын және алыстататын батырмалар: бір басса — қадаммен, басып тұрса — үздіксіз (Патша, 2026-12-30). */
export function ZoomButtons({
  onZoom, onHoldStart, onHoldStop,
}: {
  onZoom: (by: number) => void;
  onHoldStart?: (dir: 1 | -1) => void;
  onHoldStop?: () => void;
}) {
  const { c } = useTheme();
  const hue = useHue();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const holding = useRef(false);
  const heldJustNow = useRef(false);
  const stopRef = useRef(onHoldStop);
  stopRef.current = onHoldStop;

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
    if (holding.current) { holding.current = false; stopRef.current?.(); }
  }, []);

  const begin = (dir: 1 | -1) => {
    if (timer.current) clearTimeout(timer.current);
    holding.current = false;
    heldJustNow.current = false;
    timer.current = setTimeout(() => {
      timer.current = null;
      holding.current = true;
      heldJustNow.current = true;
      onHoldStart?.(dir);
    }, HOLD_DELAY);
  };

  const end = () => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    if (holding.current) {
      holding.current = false;
      onHoldStop?.();
    }
  };

  return (
    <View style={{ width: 48, borderRadius: 24, backgroundColor: c.bgBase, overflow: 'visible', ...lift }}>
      {([['zoomin', 1, 'map.in'], ['zoomout', -1, 'map.out']] as const).map(([icon, by, label]) => (
        <Pressable
          key={icon}
          onPressIn={() => begin(by)}
          onPressOut={end}
          onPress={() => {
            if (heldJustNow.current) { heldJustNow.current = false; return; }
            onZoom(by);
          }}
          accessibilityRole="button"
          accessibilityLabel={t(label)}
          style={({ pressed }) => ({ height: 46, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}
        >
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

/** Картаның үстіндегі ықшам таблетка-батырма («Осы аймақтан іздеу», сұрыптау). */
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

// Санаттар + «Тек белсенді» бір көлденең қатарда: картаның бос кеңістігін жаппайды (Патша, 2026-12-30).
const TAB = { h: 32, inset: 4 } as const;
const BAR_H = TAB.h + 2 * TAB.inset;

export function CategoryBar({
  value, onChange, activeOnly, onToggleActive,
}: {
  value: Category;
  onChange: (v: Category) => void;
  activeOnly?: boolean;
  onToggleActive?: () => void;
}) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  const [rects, setRects] = useState<Partial<Record<Category, { x: number; w: number }>>>({});
  const cur = rects[value];
  const px = useSharedValue(-1);
  const pw = useSharedValue(0);
  useEffect(() => {
    if (!cur) return;
    if (px.get() < 0) {
      px.set(cur.x);
      pw.set(cur.w);
    } else {
      px.set(withTiming(cur.x, { duration: 200, easing: EASE }));
      pw.set(withTiming(cur.w, { duration: 200, easing: EASE }));
    }
  }, [cur?.x, cur?.w, px, pw]); // eslint-disable-line react-hooks/exhaustive-deps
  const pill = useAnimatedStyle(() => ({
    opacity: pw.get() > 0 ? 1 : 0,
    width: Math.max(0, pw.get()),
    transform: [{ translateX: Math.max(0, px.get()) }],
  }));
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      keyboardShouldPersistTaps="handled"
      style={{ marginVertical: -4 }}
      contentContainerStyle={{ paddingHorizontal: 16, paddingVertical: 4, alignItems: 'center' }}
    >
      <View
        style={{ height: BAR_H, borderRadius: BAR_H / 2, backgroundColor: c.bgBase, padding: TAB.inset, flexDirection: 'row', alignItems: 'center', ...lift }}
      >
        {onToggleActive ? (
          <>
            <Pressable
              onPress={onToggleActive}
              accessibilityRole="button"
              accessibilityState={{ selected: !!activeOnly }}
              hitSlop={{ top: 6, bottom: 6 }}
              style={({ pressed }) => ({
                height: TAB.h, paddingHorizontal: 10, borderRadius: TAB.h / 2, flexDirection: 'row', alignItems: 'center', gap: 4,
                backgroundColor: activeOnly ? green.bg : 'transparent', opacity: dimmed(pressed),
              })}
            >
              <Icon name="ok" color={activeOnly ? green.fg : c.textSecondary} size={14} />
              <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 12.5, lineHeight: 16, color: activeOnly ? green.fg : c.textSecondary }}>{t('map.activeOnly')}</Text>
            </Pressable>
            <View style={{ width: 1, height: 16, backgroundColor: c.borderDefault, marginHorizontal: 3 }} />
          </>
        ) : null}
        <View style={{ flexDirection: 'row', alignItems: 'center' }}>
          <Animated.View style={[{ position: 'absolute', left: 0, top: 0, height: TAB.h, borderRadius: TAB.h / 2, backgroundColor: green.bg }, pill]} />
          {CATEGORIES.map((k) => {
            const on = k === value;
            return (
              <Pressable
                key={k}
                onLayout={(e) => {
                  const { x, width } = e.nativeEvent.layout;
                  setRects((prev) => (prev[k]?.x === x && prev[k]?.w === width ? prev : { ...prev, [k]: { x, w: width } }));
                }}
                onPress={() => onChange(k)}
                accessibilityRole="button"
                accessibilityState={{ selected: on }}
                hitSlop={{ top: 6, bottom: 6 }}
                style={({ pressed }) => ({ height: TAB.h, paddingHorizontal: 11, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}
              >
                <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 12.5, lineHeight: 16, letterSpacing: 0.1, color: on ? green.fg : c.textSecondary }}>{t(`cat.${k}` as const)}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
    </ScrollView>
  );
}
