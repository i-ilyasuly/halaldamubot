import React, { useEffect, useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { STATUS_GLYPH } from '../theme/glyphs';
import { SHADOW } from '../theme/shadow';
import { STATUS } from '../theme/status';
import { type } from '../theme/type';
import { dimmed } from '../theme/motion';
import { t } from '../i18n';
import { Glyph } from '../components/Glyph';
import { Icon } from '../components/Icon';
import { Status } from '../components/Status';
import { tap } from '../places/haptics';
import { cleanBrandTitle } from '../places/detail/model';
import type { ApiProduct } from '../api/client';
import { photo, productView, ProductView } from './model';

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
      style={{ width: size, height: size, borderRadius: 12, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', backgroundColor: has ? '#ffffff' : c.photoEmpty }}>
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
  const view = productView(p);
  const look = STATUS[scheme][view.kind];
  const statusGlyph = STATUS_GLYPH[view.kind];
  const badgeBg = scheme === 'dark' ? 'rgba(21, 27, 24, 0.92)' : 'rgba(255, 255, 255, 0.94)';

  return (
    <Pressable
      onPress={() => { tap(8); onPress(); }}
      accessibilityRole="button"
      accessibilityLabel={p.name}
      style={({ pressed }) => ({
        width: showPhoto ? CARD_W : 132,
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
            backgroundColor: hasPhoto ? '#ffffff' : c.photoEmpty,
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
          <View
            pointerEvents="none"
            style={{
              position: 'absolute',
              top: 5,
              right: 5,
              width: 22,
              height: 22,
              borderRadius: 11,
              backgroundColor: badgeBg,
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: SHADOW.lift,
            }}
          >
            <Glyph name={statusGlyph} color={look.icon} size={15} />
          </View>
        </View>
      ) : (
        <View
          pointerEvents="none"
          style={{
            position: 'absolute',
            top: 7,
            right: 7,
            width: 20,
            height: 20,
            borderRadius: 10,
            backgroundColor: look.bg,
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Glyph name={statusGlyph} color={look.icon} size={13} />
        </View>
      )}

      <View style={{ paddingHorizontal: showPhoto ? 3 : 0, paddingRight: showPhoto ? 3 : 22, gap: 2 }}>
        <Text
          numberOfLines={2}
          style={{
            ...type.labelMedium,
            color: c.textPrimary,
            minHeight: showPhoto ? 32 : undefined,
          }}
        >
          {p.name}
        </Text>
        {meta ? (
          <Text numberOfLines={1} style={{ ...type.micro, color: c.textTertiary }}>
            {meta}
          </Text>
        ) : null}
      </View>
    </Pressable>
  );
}

function ViewAllProductsCard({
  total,
  shown,
  showPhoto,
  onPress,
}: {
  total: number;
  shown: number;
  showPhoto: boolean;
  onPress: () => void;
}) {
  const { c } = useTheme();
  const extra = Math.max(1, total - shown);
  const label = t('prod.viewAllCount', { n: total });
  return (
    <Pressable
      onPress={() => { tap(10); onPress(); }}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => ({
        width: showPhoto ? CARD_W : 132,
        borderRadius: 14,
        backgroundColor: c.brandSoft,
        borderWidth: 1,
        borderColor: c.borderDefault,
        padding: 10,
        alignItems: 'center',
        justifyContent: 'center',
        gap: 6,
        opacity: dimmed(pressed),
      })}
    >
      <View
        style={{
          width: 34,
          height: 34,
          borderRadius: 17,
          backgroundColor: c.bgBase,
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <Icon name="chevR" color={c.brandSoftFg} size={17} />
      </View>
      <Text style={{ ...type.heading, color: c.brandSoftFg }}>
        +{extra}
      </Text>
      <Text
        numberOfLines={2}
        style={{
          ...type.micro,
          color: c.textSecondary,
          textAlign: 'center',
        }}
      >
        {label}
      </Text>
    </Pressable>
  );
}

/**
 * Чат жауабының басындағы (не мәтін ішіндегі) шағын көлденең тауар карточкалары.
 * Мекеме карточкасы жауаптың соңында бөлек тұратындықтан, үстіңгі тақырып жолы қойылмайды.
 */
export function ProductList({
  items,
  onPhoto,
  onOpenOrg,
  onSelectProduct,
}: {
  items: ApiProduct[];
  onPhoto: (uri: string) => void;
  onOpenOrg?: (orgKey: string, orgTitle: string) => void;
  onSelectProduct?: (p: ApiProduct) => void;
  hideHeader?: boolean;
}) {
  const firstOrg = items.find((p) => p.org)?.org ?? '';
  const firstOrgTitle = items.find((p) => p.org_title)?.org_title ?? '';
  const singleOrg = !!firstOrg && items.every((p) => !p.org || p.org === firstOrg);
  const orgTotal = singleOrg ? Math.max(0, ...items.map((p) => p.org_total ?? 0)) : 0;
  const showViewAll = singleOrg && !!onOpenOrg && orgTotal > items.length;
  const showPhotos = items.some((p) => (p.photos?.length ?? 0) > 0);

  return (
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
      {showViewAll ? (
        <ViewAllProductsCard
          total={orgTotal}
          shown={items.length}
          showPhoto={showPhotos}
          onPress={() => onOpenOrg!(firstOrg, cleanBrandTitle(firstOrgTitle) || firstOrgTitle)}
        />
      ) : null}
    </ScrollView>
  );
}
