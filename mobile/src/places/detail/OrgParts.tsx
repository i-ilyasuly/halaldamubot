import React, { useEffect, useState } from 'react';
import { Image, Pressable, ScrollView, Text, TextInput, useWindowDimensions, View } from 'react-native';
import Animated, { SharedValue, useAnimatedStyle, interpolate, Extrapolation } from 'react-native-reanimated';
import Svg, { Path } from 'react-native-svg';
import type { ApiOrgAlert, ApiOrgDetail } from '../../api/client';
import { Glyph } from '../../components/Glyph';
import { Icon } from '../../components/Icon';
import { BarFade } from '../../components/InputBar';
import { statusText } from '../../components/Status';
import { t } from '../../i18n';
import { font } from '../../theme/fonts';
import { STATUS_GLYPH } from '../../theme/glyphs';
import { dimmed } from '../../theme/motion';
import { SHADOW } from '../../theme/shadow';
import { STATUS } from '../../theme/status';
import { type } from '../../theme/type';
import { useTheme } from '../../theme/useTheme';
import { tap } from '../haptics';
import {
  orgCategoryGlyph,
  orgCertLine,
  orgStatusKind,
  OrgTab,
  positiveBadgeLabel,
  ProductBucket,
} from './model';

export const HERO_H = 264;
export const COLLAPSE_AT = 200;

/** Сақталмаған бетбелгі (+ белгісімен) — Figma-дағы жоғарғы оң жақ дөңгелек батырма. */
function BookmarkPlusIcon({ color, size = 20 }: { color: string; size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M16.82 2H7.18C5.05 2 3.32 3.74 3.32 5.86V19.95C3.32 21.75 4.61 22.51 6.19 21.64L11.07 18.93C11.59 18.64 12.43 18.64 12.94 18.93L17.82 21.64C19.4 22.52 20.69 21.76 20.69 19.95V5.86C20.68 3.74 18.95 2 16.82 2Z"
        fill={color}
        fillOpacity={0.35}
      />
      <Path
        d="M14.5 11.4H12.75V9.65C12.75 9.24 12.41 8.9 12 8.9C11.59 8.9 11.25 9.24 11.25 9.65V11.4H9.5C9.09 11.4 8.75 11.74 8.75 12.15C8.75 12.56 9.09 12.9 9.5 12.9H11.25V14.65C11.25 15.06 11.59 15.4 12 15.4C12.41 15.4 12.75 15.06 12.75 14.65V12.9H14.5C14.91 12.9 15.25 12.56 15.25 12.15C15.25 11.74 14.91 11.4 14.5 11.4Z"
        fill={color}
      />
    </Svg>
  );
}

/** Ескерту карточкасындағы алтыбұрышты леп белгісі (!). */
function AlertHexIcon({ color, size = 20 }: { color: string; size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M10.8 2.48L4.3 6.23C3.56 6.66 3.1 7.45 3.1 8.31V15.69C3.1 16.55 3.56 17.34 4.3 17.77L10.8 21.52C11.54 21.95 12.46 21.95 13.2 21.52L19.7 17.77C20.44 17.34 20.9 16.55 20.9 15.69V8.31C20.9 7.45 20.44 6.66 19.7 6.23L13.2 2.48C12.46 2.05 11.54 2.05 10.8 2.48Z"
        fill={color}
      />
      <Path
        d="M12 13.4C11.59 13.4 11.25 13.06 11.25 12.65V8.35C11.25 7.94 11.59 7.6 12 7.6C12.41 7.6 12.75 7.94 12.75 8.35V12.65C12.75 13.06 12.41 13.4 12 13.4ZM12 16.85C11.45 16.85 11 16.4 11 15.85C11 15.3 11.45 14.85 12 14.85C12.55 14.85 13 15.3 13 15.85C13 16.4 12.55 16.85 12 16.85Z"
        fill="#ffffff"
      />
    </Svg>
  );
}

/** Жоғарғы мұқаба: брендтің ресми логотипі + артқа және сақтау дөңгелек батырмалары. */
export function OrgHero({
  detail,
  topInset,
  saved,
  onBack,
  onToggleSave,
  onPhotoPress,
}: {
  detail: ApiOrgDetail;
  topInset: number;
  saved: boolean;
  onBack: () => void;
  onToggleSave: () => void;
  onPhotoPress?: (uri: string) => void;
}) {
  const { c, scheme } = useTheme();
  const { width: winW } = useWindowDimensions();
  const logoUri = detail.logo_url || detail.cover_photo || '';
  const [imgErr, setImgErr] = useState(false);
  useEffect(() => { setImgErr(false); }, [logoUri]);
  const statusKind = orgStatusKind(detail.status);
  const statusLook = STATUS[scheme][statusKind];
  const hasLogo = !!logoUri && !imgErr;
  const circleBg = scheme === 'dark' ? 'rgba(24,28,26,0.92)' : '#ffffff';
  const circleBorder = scheme === 'dark' ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.06)';
  const heroH = Math.round(HERO_H + topInset * 0.45);
  const padTop = topInset + 22;
  const padBottom = 38;
  const logoW = Math.max(120, Math.round(winW - 72));
  const logoH = Math.max(100, heroH - padTop - padBottom);

  return (
    <View style={{ width: '100%', height: heroH, backgroundColor: hasLogo ? '#ffffff' : scheme === 'dark' ? '#171c19' : '#e9ecea', overflow: 'hidden' }}>
      {hasLogo ? (
        <Pressable
          style={{
            width: '100%',
            height: heroH,
            paddingTop: padTop,
            paddingBottom: padBottom,
            paddingHorizontal: 36,
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: '#ffffff',
          }}
          disabled={!onPhotoPress}
          onPress={() => onPhotoPress?.(logoUri)}
          accessibilityRole="imagebutton"
          accessibilityLabel={t('photo.open')}
        >
          <Image
            key={logoUri}
            source={{ uri: logoUri }}
            onError={() => setImgErr(true)}
            resizeMode="contain"
            style={{ width: logoW, height: logoH }}
            accessibilityIgnoresInvertColors
          />
        </Pressable>
      ) : (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: scheme === 'dark' ? '#1b221e' : '#e9ecea' }}>
          <View style={{ width: 76, height: 76, borderRadius: 24, backgroundColor: statusLook.bg, alignItems: 'center', justifyContent: 'center' }}>
            <Glyph name={orgCategoryGlyph(detail)} color={statusLook.icon} size={38} />
          </View>
        </View>
      )}

      <View
        pointerEvents="box-none"
        style={{
          position: 'absolute',
          top: topInset + 10,
          left: 16,
          right: 16,
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <Pressable
          onPress={() => { tap(8); onBack(); }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel={t('map.back')}
          style={({ pressed }) => ({
            width: 40,
            height: 40,
            borderRadius: 20,
            backgroundColor: circleBg,
            borderWidth: 1,
            borderColor: circleBorder,
            alignItems: 'center',
            justifyContent: 'center',
            opacity: dimmed(pressed),
            boxShadow: SHADOW.lift,
          })}
        >
          <Icon name="chevL" color={c.textPrimary} size={19} />
        </Pressable>

        <Pressable
          onPress={() => { tap(10); onToggleSave(); }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel={t(saved ? 'map.saved' : 'map.save')}
          style={({ pressed }) => ({
            width: 40,
            height: 40,
            borderRadius: 20,
            backgroundColor: saved ? STATUS[scheme].active.bg : circleBg,
            borderWidth: saved ? 0 : 1,
            borderColor: circleBorder,
            alignItems: 'center',
            justifyContent: 'center',
            opacity: dimmed(pressed),
            boxShadow: SHADOW.lift,
          })}
        >
          {saved ? (
            <Icon name="bookmark" color={STATUS[scheme].active.icon} size={19} />
          ) : (
            <BookmarkPlusIcon color={c.textSecondary} size={20} />
          )}
        </Pressable>
      </View>
    </View>
  );
}

/** Төмен сырғытқанда үстінен жұмсақ шығатын жинақы тақырып + ықшам ескерту жолағы (Скриншот 2 және 4). */
export function OrgStickyHeader({
  detail,
  topInset,
  scrollY,
  scrolled,
  onBack,
  onShare,
  onAlertPress,
}: {
  detail: ApiOrgDetail;
  topInset: number;
  scrollY: SharedValue<number>;
  scrolled: boolean;
  onBack: () => void;
  onShare: () => void;
  onAlertPress?: () => void;
}) {
  const { c, scheme } = useTheme();
  const statusKind = orgStatusKind(detail.status);
  const statusLook = STATUS[scheme][statusKind];
  const alert = detail.alert;
  const isCrimson = alert?.level === 'pork' || alert?.level === 'revoked';

  const wrapStyle = useAnimatedStyle(() => {
    const p = interpolate(scrollY.value, [COLLAPSE_AT - 50, COLLAPSE_AT + 10], [0, 1], Extrapolation.CLAMP);
    return {
      opacity: p,
      transform: [{ translateY: interpolate(p, [0, 1], [-14, 0]) }],
    };
  });

  const subMeta = [
    statusText(statusKind),
    detail.cert_number ? t('org.certMini', { num: detail.cert_number }) : detail.cert_until ? t('place.until', { d: detail.cert_until }) : '',
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <Animated.View
      pointerEvents={scrolled ? 'auto' : 'none'}
      style={[
        {
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          zIndex: 20,
          paddingTop: topInset + 8,
          paddingBottom: 10,
          paddingHorizontal: 16,
          backgroundColor: c.bgBase,
          gap: 10,
        },
        wrapStyle,
      ]}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
        <Pressable
          onPress={() => { tap(8); onBack(); }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel={t('map.back')}
          style={({ pressed }) => ({
            width: 38,
            height: 38,
            borderRadius: 19,
            backgroundColor: c.bgSurface,
            alignItems: 'center',
            justifyContent: 'center',
            opacity: dimmed(pressed),
          })}
        >
          <Icon name="chevL" color={c.textPrimary} size={18} />
        </Pressable>

        <View style={{ flex: 1, alignItems: 'center', gap: 2 }}>
          <Text numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 16, lineHeight: 20, color: c.textPrimary }}>
            {detail.title}
          </Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
            <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: statusLook.icon }} />
            <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>
              {subMeta}
            </Text>
          </View>
        </View>

        <Pressable
          onPress={() => { tap(10); onShare(); }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel={t('place.shareBtn')}
          style={({ pressed }) => ({
            width: 38,
            height: 38,
            borderRadius: 19,
            backgroundColor: c.bgSurface,
            alignItems: 'center',
            justifyContent: 'center',
            opacity: dimmed(pressed),
          })}
        >
          <Icon name="share" color={c.textPrimary} size={18} />
        </Pressable>
      </View>

      {alert ? (
        <Pressable
          disabled={!alert.filter && !onAlertPress}
          onPress={() => { tap(10); onAlertPress?.(); }}
          accessibilityRole="button"
          style={({ pressed }) => ({
            flexDirection: 'row',
            alignItems: 'center',
            gap: 10,
            paddingHorizontal: 10,
            paddingVertical: 9,
            borderRadius: 14,
            backgroundColor: isCrimson
              ? c.haramBg
              : scheme === 'dark'
                ? '#3b2f0b'
                : '#fdf0c2',
            opacity: dimmed(pressed),
          })}
        >
          <View
            style={{
              width: 32,
              height: 32,
              borderRadius: 9,
              backgroundColor: isCrimson ? '#ffffff' : scheme === 'dark' ? 'rgba(255,255,255,0.14)' : '#ffffff',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <AlertHexIcon color={isCrimson ? '#99201a' : scheme === 'dark' ? '#e5b63c' : '#e5b63c'} size={18} />
          </View>
          <Text
            numberOfLines={2}
            style={{
              flex: 1,
              fontFamily: font.semibold,
              fontSize: 13.5,
              lineHeight: 18,
              color: isCrimson ? '#ffffff' : scheme === 'dark' ? '#f6d365' : '#5c3d00',
            }}
          >
            {alert.short_title || alert.title}
          </Text>
          {alert.filter ? (
            <Icon name="chevR" color={isCrimson ? '#ffffff' : scheme === 'dark' ? '#f6d365' : '#6e5013'} size={16} />
          ) : null}
        </Pressable>
      ) : null}
    </Animated.View>
  );
}

/** Толық ескерту карточкасы (Скриншот 1 — сары, Скриншот 3 — қою қызыл). */
export function OrgAlertCard({ alert, onAction }: { alert: ApiOrgAlert; onAction?: () => void }) {
  const { c, scheme } = useTheme();
  const isCrimson = alert.level === 'pork' || alert.level === 'revoked';
  const bg = isCrimson ? c.haramBg : scheme === 'dark' ? '#3b2f0b' : '#fdf0c2';
  const titleColor = isCrimson ? '#ffffff' : scheme === 'dark' ? '#f6d365' : '#5c3d00';
  const bodyColor = isCrimson ? 'rgba(255,255,255,0.92)' : scheme === 'dark' ? '#e5d28e' : '#6e5013';
  const iconBoxBg = isCrimson ? '#ffffff' : scheme === 'dark' ? 'rgba(255,255,255,0.14)' : '#ffffff';
  const iconColor = isCrimson ? '#99201a' : '#e5b63c';

  return (
    <View style={{ borderRadius: 18, backgroundColor: bg, padding: 14, flexDirection: 'row', gap: 12, alignItems: 'flex-start' }}>
      <View style={{ width: 38, height: 38, borderRadius: 11, backgroundColor: iconBoxBg, alignItems: 'center', justifyContent: 'center', marginTop: 1, flexShrink: 0 }}>
        <AlertHexIcon color={iconColor} size={21} />
      </View>
      <View style={{ flex: 1, gap: 4 }}>
        <Text style={{ fontFamily: font.bold, fontSize: 14.5, lineHeight: 20, color: titleColor }}>
          {alert.title}
        </Text>
        <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18.5, color: bodyColor }}>
          {alert.body}
        </Text>
        {alert.cta && onAction ? (
          <Pressable onPress={() => { tap(10); onAction(); }} hitSlop={8} accessibilityRole="button" style={{ alignSelf: 'flex-start', marginTop: 4 }}>
            {({ pressed }) => (
              <Text
                style={{
                  fontFamily: font.semibold,
                  fontSize: 13.5,
                  lineHeight: 18,
                  color: titleColor,
                  textDecorationLine: 'underline',
                  opacity: dimmed(pressed),
                }}
              >
                {alert.cta}
              </Text>
            )}
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

/** ҚМДБ куәлік жолағы («ҚМДБ куәлігі № 000255 · 24.08.2027 дейін»). */
export function OrgCertStrip({ detail, onPress }: { detail: ApiOrgDetail; onPress?: () => void }) {
  const { scheme } = useTheme();
  const line = orgCertLine(detail);
  if (!line) return null;
  const kind = orgStatusKind(detail.status);
  const look = STATUS[scheme][kind];

  return (
    <Pressable
      onPress={() => { tap(8); onPress?.(); }}
      accessibilityRole="button"
      style={({ pressed }) => ({
        flexDirection: 'row',
        alignItems: 'center',
        gap: 9,
        paddingHorizontal: 14,
        paddingVertical: 11,
        borderRadius: 14,
        backgroundColor: look.bg,
        opacity: dimmed(pressed),
      })}
    >
      <Glyph name="verify-bold" color={look.icon} size={18} />
      <Text numberOfLines={2} style={{ flex: 1, fontFamily: font.semibold, fontSize: 13.5, lineHeight: 18, color: look.fg }}>
        {line}
      </Text>
    </Pressable>
  );
}

/** 3 бағанды KPI статистика карточкалары (Скриншот 1 және 3). Басқанда өнімдерді сол топқа сүзеді. */
export function OrgKpiRow({
  detail,
  activeBucket,
  onPickBucket,
}: {
  detail: ApiOrgDetail;
  activeBucket: ProductBucket;
  onPickBucket: (b: ProductBucket) => void;
}) {
  const { c, scheme } = useTheme();
  const { counts, variant } = detail;
  if (counts.total === 0) return null;

  const hasPork = counts.pork > 0;
  const cards: {
    bucket: ProductBucket;
    count: number;
    label: string;
    circleBg: string;
    iconColor: string;
    glyph: 'tick-circle-bold' | 'message-question-bold' | 'close-circle-bold';
  }[] = [
    {
      bucket: 'certified',
      count: counts.certified,
      label: positiveBadgeLabel(variant),
      circleBg: STATUS[scheme].active.bg,
      iconColor: STATUS[scheme].active.icon,
      glyph: 'tick-circle-bold',
    },
    {
      bucket: 'pending',
      count: counts.pending,
      label: t('org.kpiPending'),
      circleBg: STATUS[scheme].expired.bg,
      iconColor: STATUS[scheme].expired.icon,
      glyph: 'message-question-bold',
    },
    hasPork
      ? {
          bucket: 'pork',
          count: counts.pork,
          label: t('org.kpiPork'),
          circleBg: STATUS[scheme].stopped.bg,
          iconColor: STATUS[scheme].stopped.icon,
          glyph: 'close-circle-bold',
        }
      : {
          bucket: 'uncertified',
          count: counts.uncertified,
          label: t('org.kpiUncertified'),
          circleBg: STATUS[scheme].none.bg,
          iconColor: STATUS[scheme].none.icon,
          glyph: 'close-circle-bold',
        },
  ];

  return (
    <View style={{ flexDirection: 'row', gap: 10 }}>
      {cards.map((item) => {
        const selected = activeBucket === item.bucket;
        return (
          <Pressable
            key={item.bucket}
            onPress={() => {
              tap(8);
              onPickBucket(selected ? 'all' : item.bucket);
            }}
            accessibilityRole="button"
            accessibilityState={{ selected }}
            style={({ pressed }) => ({
              flex: 1,
              borderRadius: 16,
              backgroundColor: c.bgSurface,
              paddingHorizontal: 10,
              paddingVertical: 12,
              gap: 10,
              borderWidth: selected ? 1.5 : 1,
              borderColor: selected ? item.iconColor : 'transparent',
              opacity: dimmed(pressed),
            })}
          >
            <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: item.circleBg, alignItems: 'center', justifyContent: 'center' }}>
              <Glyph name={item.glyph} color={item.iconColor} size={18} />
            </View>
            <View style={{ gap: 2 }}>
              <Text style={{ fontFamily: font.bold, fontSize: 21, lineHeight: 25, color: c.textPrimary }}>
                {item.count}
              </Text>
              <Text
                numberOfLines={1}
                adjustsFontSizeToFit
                minimumFontScale={0.82}
                style={{ fontFamily: font.regular, fontSize: 11.5, lineHeight: 15, color: c.textSecondary }}
              >
                {item.label}
              </Text>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

/** 3 қойындылы сегменттік жолақ («Өнімдер 36» · «Паспорт» · «Филиалдар»). */
export function OrgTabs({
  tab,
  productsCount,
  onChange,
}: {
  tab: OrgTab;
  productsCount: number;
  onChange: (next: OrgTab) => void;
}) {
  const { c, scheme } = useTheme();
  const items: { id: OrgTab; label: string }[] = [
    { id: 'products', label: productsCount > 0 ? `${t('org.products')} ${productsCount}` : t('org.products') },
    { id: 'passport', label: t('org.passport') },
    { id: 'branches', label: t('org.branches') },
  ];

  return (
    <View style={{ height: 44, borderRadius: 999, padding: 4, backgroundColor: c.bgSurface, flexDirection: 'row', gap: 4 }}>
      {items.map((it) => {
        const active = tab === it.id;
        return (
          <Pressable
            key={it.id}
            onPress={() => { tap(8); onChange(it.id); }}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            style={{
              flex: 1,
              borderRadius: 999,
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: active ? (scheme === 'dark' ? c.bgSurface2 : '#ffffff') : 'transparent',
              ...(active ? { shadowColor: '#000', shadowOpacity: 0.08, shadowRadius: 6, shadowOffset: { width: 0, height: 2 }, elevation: 2 } : {}),
            }}
          >
            <Text
              numberOfLines={1}
              style={{
                fontFamily: active ? font.semibold : font.medium,
                fontSize: 13.5,
                lineHeight: 18,
                color: active ? c.textPrimary : c.textSecondary,
              }}
            >
              {it.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** Төменгі екі күйлі қалқымалы жолақ: жоғарыда — «Маршрут салу» + Бөлісу; төмен сырғытқанда — ЖИ сұрақ чиптері + «Мекеме туралы сұраңыз...». */
export function OrgBottomDock({
  scrolled,
  suggestions,
  askValue,
  onAskChange,
  onAskSubmit,
  onSuggestionPress,
  onRoute,
  onRouteMenu,
  onShare,
  bottomOffset,
}: {
  scrolled: boolean;
  suggestions: string[];
  askValue: string;
  onAskChange: (v: string) => void;
  onAskSubmit: () => void;
  onSuggestionPress: (q: string) => void;
  onRoute: () => void;
  onRouteMenu: () => void;
  onShare: () => void;
  bottomOffset: number;
}) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  const routeBg = scheme === 'dark' ? '#258043' : '#1f7a3e';
  const hasText = askValue.trim().length > 0;
  const dockH = scrolled ? (suggestions.length ? 108 : 66) : 66;

  return (
    <View
      pointerEvents="box-none"
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 0,
        paddingBottom: bottomOffset,
        zIndex: 15,
      }}
    >
      <BarFade height={dockH + bottomOffset} bottom={0} />
      {scrolled ? (
        <View pointerEvents="box-none" style={{ gap: 8, paddingTop: 4 }}>
          {suggestions.length > 0 ? (
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              keyboardShouldPersistTaps="handled"
              contentContainerStyle={{ paddingHorizontal: 16, gap: 8, paddingVertical: 2 }}
            >
              {suggestions.map((q) => (
                <Pressable
                  key={q}
                  onPress={() => { tap(10); onSuggestionPress(q); }}
                  accessibilityRole="button"
                  style={({ pressed }) => ({
                    height: 36,
                    paddingHorizontal: 12,
                    borderRadius: 999,
                    backgroundColor: scheme === 'dark' ? c.bgSurface : '#ffffff',
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: 6,
                    opacity: dimmed(pressed),
                    boxShadow: SHADOW.lift,
                  })}
                >
                  <Glyph name="magic-star" color={green.icon} size={15} />
                  <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 13, lineHeight: 17, color: c.textPrimary }}>
                    {q}
                  </Text>
                </Pressable>
              ))}
            </ScrollView>
          ) : null}

          <View
            style={{
              marginHorizontal: 16,
              height: 52,
              borderRadius: 26,
              backgroundColor: scheme === 'dark' ? c.bgSurface : '#ffffff',
              flexDirection: 'row',
              alignItems: 'center',
              paddingLeft: 16,
              paddingRight: 7,
              gap: 10,
              boxShadow: SHADOW.bar,
            }}
          >
            <View style={{ flexShrink: 0 }}>
              <Glyph name="magic-star" color={green.icon} size={19} />
            </View>
            <TextInput
              value={askValue}
              onChangeText={onAskChange}
              placeholder={t('org.askPlaceholder')}
              placeholderTextColor={c.textTertiary}
              returnKeyType="send"
              onSubmitEditing={onAskSubmit}
              selectionColor={c.select}
              cursorColor={c.halalFg}
              selectionHandleColor={c.halalFg}
              style={{
                flex: 1,
                minWidth: 0,
                ...type.body,
                fontSize: 15,
                color: c.textPrimary,
                paddingVertical: 0,
                outlineStyle: 'none' as never,
              }}
            />
            <Pressable
              onPress={() => { tap(10); onAskSubmit(); }}
              accessibilityRole="button"
              accessibilityLabel={t('rep.send')}
              style={({ pressed }) => ({
                width: 38,
                height: 38,
                borderRadius: 19,
                flexShrink: 0,
                backgroundColor: c.halalBg,
                alignItems: 'center',
                justifyContent: 'center',
                opacity: hasText ? dimmed(pressed) : 0.72,
              })}
            >
              <Glyph name="send-2" color={c.halalFg} size={18} />
            </Pressable>
          </View>
        </View>
      ) : (
        <View style={{ paddingHorizontal: 16, paddingTop: 4, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
          <Pressable
            onPress={() => { tap(10); onRoute(); }}
            onLongPress={() => { tap(16); onRouteMenu(); }}
            delayLongPress={360}
            accessibilityRole="button"
            accessibilityLabel={t('org.route')}
            style={({ pressed }) => ({
              flex: 1,
              height: 50,
              borderRadius: 999,
              backgroundColor: routeBg,
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 9,
              opacity: dimmed(pressed),
            })}
          >
            <Glyph name="routing-2" color="#ffffff" size={20} />
            <Text style={{ fontFamily: font.semibold, fontSize: 15.5, lineHeight: 20, color: '#ffffff' }}>
              {t('org.route')}
            </Text>
          </Pressable>

          <Pressable
            onPress={() => { tap(10); onShare(); }}
            accessibilityRole="button"
            accessibilityLabel={t('place.shareBtn')}
            style={({ pressed }) => ({
              width: 50,
              height: 50,
              borderRadius: 25,
              backgroundColor: c.bgSurface,
              alignItems: 'center',
              justifyContent: 'center',
              opacity: dimmed(pressed),
            })}
          >
            <Icon name="share" color={c.textPrimary} size={21} />
          </Pressable>
        </View>
      )}
    </View>
  );
}

/** Тақырып блогы: брендтің ресми логосы + атауы + мекенжайы/түрі + оң жақ мәртебе белгісі. */
export function OrgHeaderRow({ detail, subtitle }: { detail: ApiOrgDetail; subtitle: string }) {
  const { c, scheme } = useTheme();
  const kind = orgStatusKind(detail.status);
  const look = STATUS[scheme][kind];
  const logoUri = detail.logo_url || detail.cover_photo || '';
  const [logoErr, setLogoErr] = useState(false);
  useEffect(() => { setLogoErr(false); }, [logoUri]);
  const hasLogo = !!logoUri && !logoErr;

  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View
        style={{
          width: 52,
          height: 52,
          borderRadius: 15,
          backgroundColor: hasLogo ? '#ffffff' : look.bg,
          borderWidth: hasLogo ? 1 : 0,
          borderColor: c.borderDefault,
          overflow: 'hidden',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        {hasLogo ? (
          <Image
            key={logoUri}
            source={{ uri: logoUri }}
            onError={() => setLogoErr(true)}
            resizeMode="contain"
            style={{ width: 44, height: 44 }}
            accessibilityIgnoresInvertColors
          />
        ) : (
          <Glyph name={orgCategoryGlyph(detail)} color={look.icon} size={26} />
        )}
      </View>

      <View style={{ flex: 1, minWidth: 0, gap: 3 }}>
        <Text numberOfLines={2} style={{ fontFamily: font.bold, fontSize: 22, lineHeight: 26, color: c.textPrimary }}>
          {detail.title}
        </Text>
        {subtitle ? (
          <Text numberOfLines={2} style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 17.5, color: c.textSecondary }}>
            {subtitle}
          </Text>
        ) : null}
      </View>

      <View
        style={{
          flexShrink: 0,
          flexDirection: 'row',
          alignItems: 'center',
          gap: 5,
          paddingVertical: 6,
          paddingLeft: 10,
          paddingRight: 12,
          borderRadius: 10,
          backgroundColor: look.bg,
        }}
      >
        <Glyph name={STATUS_GLYPH[kind]} color={look.icon} size={18} />
        <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 13.5, lineHeight: 17, color: look.fg }}>
          {statusText(kind)}
        </Text>
      </View>
    </View>
  );
}
