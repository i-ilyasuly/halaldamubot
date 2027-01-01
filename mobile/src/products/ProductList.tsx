import React, { useEffect, useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { dimmed } from '../theme/motion';
import { STATUS } from '../theme/status';
import { t } from '../i18n';
import { Glyph } from '../components/Glyph';
import { Icon } from '../components/Icon';
import { Status } from '../components/Status';
import { tap } from '../places/haptics';
import { cleanBrandTitle } from '../places/detail/model';
import type { ApiProduct } from '../api/client';
import { photo, ProductView } from './model';

const CARD_W = 108;
const IMG_SIZE = CARD_W - 10; // 98×98 нақты сандық өлшем (Android Fabric үшін қауіпсіз)

export const ProductBadge = ({ v, short }: { v: ProductView; short?: boolean }) => <Status kind={v.kind} text={short ? v.short : v.badge} />;

/** Тауардың суреті. Ақ фонда тұрады: қаптама суреттерінің көбі ақ фонда түсірілген. Жоқ болса не ашылмаса, бос белгі. */
export function ProductPhoto({ url, size, onPress }: { url?: string; size: number; onPress?: () => void }) {
  const { c } = useTheme();
  const [step, setStep] = useState(0);
  useEffect(() => { setStep(0); }, [url]);
  const has = !!url && step < 2;
  const uri = has ? photo(url, step === 0 ? 320 : 1080) : '';
  return (
    <Pressable disabled={!has || !onPress} onPress={onPress} accessibilityRole="imagebutton" accessibilityLabel={t('photo.open')}
      style={{ width: size, height: size, borderRadius: 12, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', backgroundColor: has ? '#ffffff' : c.bgSurface2 }}>
      {has ? (
        <Image
          key={`${uri}-${step}`}
          source={{ uri }}
          onError={() => setStep((s) => s + 1)}
          resizeMode="contain"
          style={{ width: size, height: size }}
          accessibilityIgnoresInvertColors
        />
      ) : (
        <Icon name="image" color={c.textTertiary} size={18} />
      )}
    </Pressable>
  );
}

function MiniProductCard({
  p,
  showPhoto,
  showBrand,
  onPress,
}: {
  p: ApiProduct;
  showPhoto: boolean;
  showBrand?: boolean;
  onPress: () => void;
}) {
  const { c, scheme } = useTheme();
  const url = p.photos?.[0];
  const [step, setStep] = useState(0);
  useEffect(() => { setStep(0); }, [url]);
  const hasPhoto = showPhoto && !!url && step < 2;
  const imgUri = hasPhoto ? photo(url, step === 0 ? 320 : 1080) : '';
  const brandLabel = showBrand && p.org_title ? (cleanBrandTitle(p.org_title) || p.org_title) : '';
  const meta = brandLabel || p.weight || '';

  return (
    <Pressable
      onPress={() => { tap(8); onPress(); }}
      accessibilityRole="button"
      accessibilityLabel={p.name}
      style={({ pressed }) => ({
        width: showPhoto ? CARD_W : 128,
        borderRadius: 14,
        backgroundColor: c.bgSurface,
        padding: showPhoto ? 5 : 9,
        paddingBottom: 8,
        gap: showPhoto ? 6 : 3,
        opacity: dimmed(pressed),
      })}
    >
      {showPhoto ? (
        <View
          style={{
            width: IMG_SIZE,
            height: IMG_SIZE,
            borderRadius: 10,
            overflow: 'hidden',
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: hasPhoto ? '#ffffff' : scheme === 'dark' ? c.bgSurface2 : '#e5e9e6',
          }}
        >
          {hasPhoto ? (
            <Image
              key={`${imgUri}-${step}`}
              source={{ uri: imgUri }}
              onError={() => setStep((s) => s + 1)}
              resizeMode="contain"
              style={{ width: IMG_SIZE, height: IMG_SIZE }}
              accessibilityIgnoresInvertColors
            />
          ) : (
            <Glyph name="gallery" color={c.textTertiary} size={22} />
          )}
        </View>
      ) : null}

      <View style={{ paddingHorizontal: showPhoto ? 3 : 0, gap: 2 }}>
        <Text
          numberOfLines={2}
          style={{
            fontFamily: font.medium,
            fontSize: 12,
            lineHeight: 15.5,
            color: c.textPrimary,
            minHeight: showPhoto ? 31 : undefined,
          }}
        >
          {p.name}
        </Text>
        {meta ? (
          <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 11, lineHeight: 14, color: c.textTertiary }}>
            {meta}
          </Text>
        ) : null}
      </View>
    </Pressable>
  );
}

/**
 * Чат жауабының басындағы (не мәтін ішіндегі) шағын көлденең тауар карточкалары.
 * Бір мекеменің тауарлары болса, үстіңгі оң жақта «Мекемеге өту» батырмасы мекеме бетіне (`/place`) апарады.
 */
export function ProductList({
  items,
  onPhoto,
  onOpenOrg,
  onSelectProduct,
  hideHeader,
}: {
  items: ApiProduct[];
  onPhoto: (uri: string) => void;
  onOpenOrg?: (orgKey: string, orgTitle: string) => void;
  onSelectProduct?: (p: ApiProduct) => void;
  hideHeader?: boolean;
}) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  const firstOrg = items.find((p) => p.org)?.org ?? '';
  const rawOrgTitle = items.find((p) => p.org === firstOrg)?.org_title ?? '';
  const firstOrgTitle = cleanBrandTitle(rawOrgTitle) || rawOrgTitle;
  const singleOrg = !!firstOrg && items.every((p) => !p.org || p.org === firstOrg);
  const showPhotos = items.some((p) => (p.photos?.length ?? 0) > 0);

  return (
    <View style={{ gap: 6 }}>
      {!hideHeader && singleOrg && firstOrg && onOpenOrg ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8 }}>
          <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.medium, fontSize: 12.5, lineHeight: 16, color: c.textSecondary }}>
            {firstOrgTitle}
          </Text>
          <Pressable
            onPress={() => { tap(10); onOpenOrg(firstOrg, firstOrgTitle); }}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={t('prod.viewAll')}
            style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 2, opacity: dimmed(pressed) })}
          >
            <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 17, color: green.fg }}>
              {t('prod.viewAll')}
            </Text>
            <Icon name="chevR" color={green.fg} size={14} />
          </Pressable>
        </View>
      ) : null}

      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        style={{ marginHorizontal: -16 }}
        contentContainerStyle={{ paddingHorizontal: 16, gap: 8 }}
      >
        {items.map((p) => (
          <MiniProductCard
            key={p.id}
            p={p}
            showPhoto={showPhotos}
            showBrand={!singleOrg}
            onPress={() => {
              if (onSelectProduct) onSelectProduct(p);
              else if (p.photos?.[0]) onPhoto(photo(p.photos[0], 1080));
              else if (p.org && onOpenOrg) onOpenOrg(p.org, p.org_title);
            }}
          />
        ))}
      </ScrollView>
    </View>
  );
}
