import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Image, Linking, Modal, Pressable, ScrollView, Text, TextInput, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { ApiOrgBranch, ApiOrgDetail, ApiOrgProduct, ApiProduct, OrgVariant } from '../../api/client';
import { Glyph } from '../../components/Glyph';
import { Icon } from '../../components/Icon';
import { Status, statusText } from '../../components/Status';
import { t } from '../../i18n';
import { photo, productAsk, productNote, productView } from '../../products/model';
import { font } from '../../theme/fonts';
import { dimmed } from '../../theme/motion';
import { SHADOW } from '../../theme/shadow';
import { STATUS } from '../../theme/status';
import { type } from '../../theme/type';
import { useTheme } from '../../theme/useTheme';
import { metres } from '../address';
import { tap } from '../haptics';
import { fmtDist } from '../mapPlaces';
import {
  cleanBrandTitle,
  filterOrgProducts,
  orgStatusKind,
  positiveBadgeLabel,
  productCardBadge,
  ProductBucket,
} from './model';

function ProductTile({
  p,
  variant,
  width,
  onPress,
}: {
  p: ApiOrgProduct;
  variant: OrgVariant;
  width: number;
  onPress: () => void;
}) {
  const { c, scheme } = useTheme();
  const url = p.photos?.[0];
  // 0 — 320.webp, 1 — 1080.webp (резерв), 2 — ашылмады. URL ауысса күйі тазарады.
  const [step, setStep] = useState(0);
  useEffect(() => { setStep(0); }, [url]);
  const hasPhoto = !!url && step < 2;
  const imgUri = hasPhoto ? photo(url, step === 0 ? 320 : 1080) : '';
  const imgSize = Math.max(80, width - 12);
  const badge = productCardBadge(p, variant);
  const look = STATUS[scheme][badge.kind];
  const meta = p.weight || '';
  const badgeGlyph =
    badge.kind === 'active' || badge.kind === 'allowed'
      ? 'tick-circle-bold'
      : badge.kind === 'haram'
        ? 'close-circle-bold'
        : badge.kind === 'expired'
          ? 'message-question-bold'
          : 'close-circle-bold';

  return (
    <Pressable
      onPress={() => { tap(8); onPress(); }}
      accessibilityRole="button"
      accessibilityLabel={p.name}
      style={({ pressed }) => ({
        width,
        borderRadius: 18,
        backgroundColor: c.bgSurface,
        padding: 6,
        paddingBottom: 11,
        opacity: dimmed(pressed),
      })}
    >
      <View
        style={{
          width: imgSize,
          height: imgSize,
          borderRadius: 14,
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
            style={{ width: imgSize, height: imgSize }}
            accessibilityIgnoresInvertColors
          />
        ) : (
          <Glyph name="gallery" color={c.textTertiary} size={32} />
        )}
      </View>

      <View style={{ paddingHorizontal: 5, paddingTop: 10, gap: 4 }}>
        <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 14, lineHeight: 18.5, color: c.textPrimary, minHeight: 37 }}>
          {p.name}
        </Text>
        {meta ? (
          <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>
            {meta}
          </Text>
        ) : (
          <View style={{ height: 16 }} />
        )}
        <View
          style={{
            marginTop: 4,
            alignSelf: 'flex-start',
            maxWidth: '100%',
            flexDirection: 'row',
            alignItems: 'center',
            gap: 5,
            paddingHorizontal: 8,
            paddingVertical: 4,
            borderRadius: 8,
            backgroundColor: look.bg,
          }}
        >
          <Glyph name={badgeGlyph} color={look.icon} size={14} />
          <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 15, color: look.fg, flexShrink: 1 }}>
            {badge.label}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}

/** Суреті жоқ мекемелер (мыс. тек мәзір тізімі бар кафе) үшін бос сұр төртбұрышсыз жинақы қатар. */
function CompactProductRow({
  p,
  variant,
  onPress,
}: {
  p: ApiOrgProduct;
  variant: OrgVariant;
  onPress: () => void;
}) {
  const { c, scheme } = useTheme();
  const badge = productCardBadge(p, variant);
  const look = STATUS[scheme][badge.kind];
  const meta = [p.category, p.weight].filter(Boolean).join(' · ');
  const badgeGlyph =
    badge.kind === 'active'
      ? 'tick-circle-bold'
      : badge.kind === 'haram'
        ? 'close-circle-bold'
        : badge.kind === 'expired'
          ? 'message-question-bold'
          : 'close-circle-bold';

  return (
    <Pressable
      onPress={() => { tap(8); onPress(); }}
      accessibilityRole="button"
      accessibilityLabel={p.name}
      style={({ pressed }) => ({
        borderRadius: 16,
        backgroundColor: c.bgSurface,
        paddingHorizontal: 13,
        paddingVertical: 12,
        flexDirection: 'row',
        alignItems: 'center',
        gap: 11,
        opacity: dimmed(pressed),
      })}
    >
      <View style={{ width: 34, height: 34, borderRadius: 11, backgroundColor: look.bg, alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
        <Glyph name={badgeGlyph} color={look.icon} size={18} />
      </View>
      <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
        <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 14.5, lineHeight: 19, color: c.textPrimary }}>
          {p.name}
        </Text>
        {meta ? (
          <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 12.5, lineHeight: 16.5, color: c.textSecondary }}>
            {meta}
          </Text>
        ) : null}
      </View>
      <View
        style={{
          flexShrink: 0,
          paddingHorizontal: 9,
          paddingVertical: 4,
          borderRadius: 8,
          backgroundColor: look.bg,
        }}
      >
        <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 15, color: look.fg }}>
          {badge.label}
        </Text>
      </View>
    </Pressable>
  );
}

/** Өнімдер қойындысы: іздеу жолағы, санат чиптері, 2 бағанды өнім карточкалары (Скриншот 2 және 4). */
export function ProductsTab({
  detail,
  loading,
  query,
  onQueryChange,
  category,
  onCategoryChange,
  bucket,
  onBucketChange,
  onSelectProduct,
}: {
  detail: ApiOrgDetail;
  loading: boolean;
  query: string;
  onQueryChange: (v: string) => void;
  category: string;
  onCategoryChange: (c: string) => void;
  bucket: ProductBucket;
  onBucketChange: (b: ProductBucket) => void;
  onSelectProduct: (p: ApiOrgProduct) => void;
}) {
  const { c, scheme } = useTheme();
  const { width: screenW } = useWindowDimensions();
  const cardW = Math.floor((Math.min(screenW, 540) - 32 - 10) / 2);

  const filtered = useMemo(
    () => filterOrgProducts(detail.products, query, category, bucket),
    [detail.products, query, category, bucket],
  );

  const bucketLabel =
    bucket === 'pork'
      ? t('org.kpiPork')
      : bucket === 'uncertified'
        ? t('org.kpiUncertified')
        : bucket === 'pending'
          ? t('org.kpiPending')
          : bucket === 'certified'
            ? positiveBadgeLabel(detail.variant)
            : '';

  if (loading && detail.products.length === 0) {
    return (
      <View style={{ paddingVertical: 40, alignItems: 'center', gap: 10 }}>
        <ActivityIndicator color={c.brandPrimary} />
        <Text style={{ ...type.label, color: c.textSecondary }}>{t('org.loading')}</Text>
      </View>
    );
  }

  if (detail.products.length === 0) {
    return (
      <View style={{ paddingVertical: 32, paddingHorizontal: 16, borderRadius: 18, backgroundColor: c.bgSurface, alignItems: 'center', gap: 6 }}>
        <Glyph name="gallery" color={c.textTertiary} size={28} />
        <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center' }}>{t('org.noProducts')}</Text>
      </View>
    );
  }

  return (
    <View style={{ gap: 12 }}>
      {/* Іздеу жолағы: «36 өнімнен іздеу» / «18 өнімнен іздеу» */}
      <View
        style={{
          height: 44,
          borderRadius: 22,
          backgroundColor: c.bgSurface,
          paddingHorizontal: 14,
          flexDirection: 'row',
          alignItems: 'center',
          gap: 10,
        }}
      >
        <View style={{ flexShrink: 0 }}>
          <Glyph name="search" color={c.textTertiary} size={19} />
        </View>
        <TextInput
          value={query}
          onChangeText={onQueryChange}
          placeholder={t('org.searchProducts', { n: detail.counts.total || detail.products.length })}
          placeholderTextColor={c.textTertiary}
          returnKeyType="search"
          style={{
            flex: 1,
            minWidth: 0,
            fontFamily: font.regular,
            fontSize: 14.5,
            color: c.textPrimary,
            paddingVertical: 0,
            outlineStyle: 'none' as never,
          }}
        />
        {query ? (
          <Pressable onPress={() => onQueryChange('')} hitSlop={8} accessibilityRole="button" accessibilityLabel={t('map.clear')} style={{ flexShrink: 0 }}>
            <Icon name="close" color={c.textTertiary} size={16} />
          </Pressable>
        ) : null}
      </View>

      {/* Санат чиптері + белсенді күй сүзгісі */}
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ gap: 8, paddingVertical: 2 }}
      >
        {bucket !== 'all' ? (
          <Pressable
            onPress={() => { tap(8); onBucketChange('all'); }}
            accessibilityRole="button"
            style={{
              height: 36,
              paddingHorizontal: 14,
              borderRadius: 999,
              flexDirection: 'row',
              alignItems: 'center',
              gap: 6,
              backgroundColor:
                bucket === 'pork'
                  ? c.haramBg
                  : bucket === 'certified'
                    ? STATUS[scheme].active.bg
                    : STATUS[scheme].expired.bg,
            }}
          >
            <Text
              style={{
                fontFamily: font.semibold,
                fontSize: 13.5,
                color:
                  bucket === 'pork'
                    ? '#ffffff'
                    : bucket === 'certified'
                      ? STATUS[scheme].active.fg
                      : STATUS[scheme].expired.fg,
              }}
            >
              {bucketLabel}
            </Text>
            <Icon
              name="close"
              color={
                bucket === 'pork'
                  ? '#ffffff'
                  : bucket === 'certified'
                    ? STATUS[scheme].active.fg
                    : STATUS[scheme].expired.fg
              }
              size={14}
            />
          </Pressable>
        ) : null}

        {['all', ...detail.categories].map((cat) => {
          const active = category === cat;
          const label = cat === 'all' ? t('org.all') : cat;
          const green = STATUS[scheme].active;
          return (
            <Pressable
              key={cat}
              onPress={() => { tap(8); onCategoryChange(cat); }}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
              style={({ pressed }) => ({
                height: 36,
                paddingHorizontal: 16,
                borderRadius: 999,
                alignItems: 'center',
                justifyContent: 'center',
                backgroundColor: active ? green.bg : c.bgSurface,
                opacity: dimmed(pressed),
              })}
            >
              <Text
                style={{
                  fontFamily: active ? font.semibold : font.medium,
                  fontSize: 13.5,
                  color: active ? green.fg : c.textPrimary,
                }}
              >
                {label}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      {/* Суреті бар мекемеде 2 бағанды фото-тор, суреті жоқта — бос шаршысыз жинақы тізім */}
      {filtered.length === 0 ? (
        <View style={{ paddingVertical: 28, alignItems: 'center', gap: 10 }}>
          <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center' }}>{t('org.searchEmpty')}</Text>
          {(bucket !== 'all' || category !== 'all' || query) ? (
            <Pressable
              onPress={() => { tap(8); onBucketChange('all'); onCategoryChange('all'); onQueryChange(''); }}
              style={{ paddingHorizontal: 14, paddingVertical: 8, borderRadius: 999, backgroundColor: c.bgSurface }}
            >
              <Text style={{ ...type.labelStrong, color: c.textPrimary }}>{t('org.filterClear')}</Text>
            </Pressable>
          ) : null}
        </View>
      ) : detail.products.some((p) => (p.photos?.length ?? 0) > 0) ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
          {filtered.map((p) => (
            <ProductTile key={p.id} p={p} variant={detail.variant} width={cardW} onPress={() => onSelectProduct(p)} />
          ))}
        </View>
      ) : (
        <View style={{ gap: 8 }}>
          {filtered.map((p) => (
            <CompactProductRow key={p.id} p={p} variant={detail.variant} onPress={() => onSelectProduct(p)} />
          ))}
        </View>
      )}
    </View>
  );
}

/** Паспорт қойындысы: сипаттама, ҚМДБ сертификаттары, маңызды ескертулер, негізгі деректер, ЖҚС. */
export function PassportTab({ detail }: { detail: ApiOrgDetail }) {
  const { c, scheme } = useTheme();
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const groupedFields = useMemo(() => {
    const map = new Map<string, { name: string; value: string }[]>();
    for (const f of detail.fields) {
      if (/баға|цена|прайс/i.test(f.name || '')) continue;
      const grp = f.group || t('org.factsTitle');
      const arr = map.get(grp) ?? [];
      arr.push({ name: f.name, value: f.value });
      map.set(grp, arr);
    }
    return [...map.entries()];
  }, [detail.fields]);

  return (
    <View style={{ gap: 14 }}>
      {detail.desc.length > 0 ? (
        <View style={{ padding: 14, borderRadius: 18, backgroundColor: c.bgSurface, gap: 8 }}>
          <Text style={{ ...type.heading, color: c.textPrimary }}>{t('org.about')}</Text>
          {detail.desc.map((p, i) => (
            <Text key={i} selectable style={{ ...type.body, color: c.textSecondary, lineHeight: 21 }}>
              {p}
            </Text>
          ))}
        </View>
      ) : null}

      {detail.certificates.length > 0 ? (
        <View style={{ padding: 14, borderRadius: 18, backgroundColor: c.bgSurface, gap: 10 }}>
          <Text style={{ ...type.heading, color: c.textPrimary }}>{t('org.certsTitle')}</Text>
          {detail.certificates.map((cert, i) => {
            const kind = orgStatusKind(cert.status);
            return (
              <View
                key={i}
                style={{
                  padding: 12,
                  borderRadius: 14,
                  backgroundColor: c.bgBase,
                  gap: 6,
                }}
              >
                <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <Text style={{ flex: 1, ...type.bodyStrong, color: c.textPrimary }}>
                    {cert.number ? `№ ${cert.number}` : cert.title}
                  </Text>
                  <Status kind={kind} text={statusText(kind)} />
                </View>
                {cert.until ? (
                  <Text style={{ ...type.label, color: c.textSecondary }}>
                    {cert.status === 'expired' ? t('card.expiredSub', { d: cert.until }) : t('place.cert', { d: cert.until })}
                  </Text>
                ) : null}
                {cert.url ? (
                  <Pressable
                    onPress={() => { tap(8); Linking.openURL(cert.url).catch(() => {}); }}
                    accessibilityRole="link"
                    style={{ alignSelf: 'flex-start', paddingTop: 2 }}
                  >
                    <Text style={{ ...type.labelStrong, color: c.link, textDecorationLine: 'underline' }}>
                      {t('org.openQmdb')}
                    </Text>
                  </Pressable>
                ) : null}
              </View>
            );
          })}
        </View>
      ) : null}

      {detail.conflicts.length > 0 ? (
        <View style={{ padding: 14, borderRadius: 18, backgroundColor: scheme === 'dark' ? '#3b2f0b' : '#fdf0c2', gap: 8 }}>
          <Text style={{ ...type.heading, color: scheme === 'dark' ? '#f6d365' : '#5c3d00' }}>{t('org.conflictsTitle')}</Text>
          {detail.conflicts.map((item, i) => (
            <Text key={i} style={{ ...type.body, color: scheme === 'dark' ? '#e5d28e' : '#6e5013', lineHeight: 20 }}>
              • {item}
            </Text>
          ))}
        </View>
      ) : null}

      {groupedFields.map(([group, rows]) => (
        <View key={group} style={{ padding: 14, borderRadius: 18, backgroundColor: c.bgSurface, gap: 10 }}>
          <Text style={{ ...type.heading, color: c.textPrimary }}>{group}</Text>
          {rows.map((r, i) => (
            <View
              key={`${r.name}-${i}`}
              style={{
                paddingTop: i === 0 ? 0 : 8,
                borderTopWidth: i === 0 ? 0 : 1,
                borderTopColor: c.borderDefault,
                gap: 2,
              }}
            >
              <Text style={{ ...type.label, color: c.textTertiary }}>{r.name}</Text>
              <Text selectable style={{ ...type.body, color: c.textPrimary }}>{r.value}</Text>
            </View>
          ))}
        </View>
      ))}

      {detail.faq.length > 0 ? (
        <View style={{ padding: 14, borderRadius: 18, backgroundColor: c.bgSurface, gap: 8 }}>
          <Text style={{ ...type.heading, color: c.textPrimary }}>{t('org.faqTitle')}</Text>
          {detail.faq.map((item, i) => {
            const open = openFaq === i;
            return (
              <Pressable
                key={i}
                onPress={() => { tap(6); setOpenFaq(open ? null : i); }}
                style={{
                  padding: 12,
                  borderRadius: 14,
                  backgroundColor: c.bgBase,
                  gap: 6,
                }}
              >
                <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <Text style={{ flex: 1, ...type.bodyStrong, color: c.textPrimary }}>{item.q}</Text>
                  <Icon name={open ? 'arrowup' : 'arrowdown'} color={c.textTertiary} size={16} />
                </View>
                {open ? <Text style={{ ...type.body, color: c.textSecondary, lineHeight: 20 }}>{item.a}</Text> : null}
              </Pressable>
            );
          })}
        </View>
      ) : null}

      <Text style={{ ...type.label, color: c.textTertiary, textAlign: 'center', paddingTop: 4 }}>
        {detail.verified_at ? t('org.verified', { d: detail.verified_at }) : t('org.sourceOnly')}
      </Text>
    </View>
  );
}

/** Филиалдар қойындысы: барлық мекенжайлар, қашықтығы және 2GIS бағыт батырмасы. */
export function BranchesTab({
  detail,
  me,
  onRouteBranch,
  onRouteMenuBranch,
}: {
  detail: ApiOrgDetail;
  me: { lat: number; lon: number } | null;
  onRouteBranch: (b: ApiOrgBranch) => void;
  onRouteMenuBranch: (b: ApiOrgBranch) => void;
}) {
  const { c } = useTheme();
  const list = useMemo(() => {
    const items = detail.branches.length
      ? detail.branches
      : detail.address
        ? [{ id: detail.id, name: '', city: detail.city, address: detail.address, lat: detail.lat, lon: detail.lon }]
        : [];
    if (!me) return items.map((b) => ({ ...b, m: null as number | null }));
    return items
      .map((b) => ({
        ...b,
        m: typeof b.lat === 'number' && typeof b.lon === 'number' ? metres(me, { lat: b.lat, lon: b.lon }) : null,
      }))
      .sort((a, b) => (a.m ?? Infinity) - (b.m ?? Infinity));
  }, [detail, me]);

  if (!list.length) {
    return (
      <View style={{ paddingVertical: 32, paddingHorizontal: 16, borderRadius: 18, backgroundColor: c.bgSurface, alignItems: 'center', gap: 6 }}>
        <Icon name="pin" color={c.textTertiary} size={24} />
        <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center' }}>{t('org.noBranches')}</Text>
      </View>
    );
  }

  return (
    <View style={{ gap: 10 }}>
      {list.map((b) => (
        <View
          key={b.id}
          style={{
            padding: 14,
            borderRadius: 18,
            backgroundColor: c.bgSurface,
            flexDirection: 'row',
            alignItems: 'center',
            gap: 12,
          }}
        >
          <View style={{ width: 38, height: 38, borderRadius: 12, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="pin" color={c.textPrimary} size={19} />
          </View>
          <View style={{ flex: 1, gap: 2 }}>
            {b.name ? (
              <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>
                {b.name}
              </Text>
            ) : null}
            <Text style={{ ...type.body, color: b.name ? c.textSecondary : c.textPrimary, lineHeight: 19 }}>
              {b.address}
            </Text>
            {b.m !== null ? (
              <Text style={{ ...type.label, color: c.textTertiary }}>{fmtDist(b.m)}</Text>
            ) : null}
          </View>
          <Pressable
            onPress={() => { tap(10); onRouteBranch(b); }}
            onLongPress={() => { tap(16); onRouteMenuBranch(b); }}
            delayLongPress={360}
            accessibilityRole="button"
            accessibilityLabel={t('org.branchRoute')}
            style={({ pressed }) => ({
              height: 36,
              paddingHorizontal: 12,
              borderRadius: 999,
              backgroundColor: c.halalBg,
              flexDirection: 'row',
              alignItems: 'center',
              gap: 5,
              opacity: dimmed(pressed),
            })}
          >
            <Glyph name="routing-2" color={c.halalFg} size={15} />
            <Text style={{ fontFamily: font.semibold, fontSize: 12.5, color: c.halalFg }}>{t('org.branchRoute')}</Text>
          </Pressable>
        </View>
      ))}
    </View>
  );
}

/** Өнім карточкасын басқанда ашылатын толық терезе (үлкен сурет, мәртебе түсіндірмесі, бренд беті, штрих-код, ЖИ-ден сұрау). */
export function ProductDetailModal({
  product,
  variant,
  onClose,
  onZoomPhoto,
  onOpenOrg,
  onAskAi,
}: {
  product: (ApiProduct & { category?: string }) | null;
  variant: OrgVariant;
  onClose: () => void;
  onZoomPhoto: (uri: string) => void;
  onOpenOrg?: (orgKey: string, orgTitle: string) => void;
  onAskAi: (question: string) => void;
}) {
  const { c, scheme } = useTheme();
  const insets = useSafeAreaInsets();
  const { width: winW } = useWindowDimensions();
  const mainPhoto = product?.photos?.[0] ?? '';
  const [step, setStep] = useState(0);
  useEffect(() => { setStep(0); }, [mainPhoto]);

  if (!product) return null;

  const v = productView(product);
  const cardBadge = productCardBadge({ ...product, category: product.category ?? '' }, variant);
  const note = productNote(product);
  const hasPhoto = !!mainPhoto && step < 2;
  const imgUri = hasPhoto ? photo(mainPhoto, step === 0 ? 1080 : 320) : '';
  const imgW = Math.max(160, Math.round(winW - 38));
  const brandTitle = cleanBrandTitle(product.org_title) || product.org_title || '';
  const subParts = [product.category || brandTitle, product.weight].filter(Boolean);

  return (
    <Modal visible transparent animationType="fade" statusBarTranslucent onRequestClose={onClose}>
      <View style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' }}>
        <Pressable style={{ flex: 1 }} onPress={onClose} />
        <View
          style={{
            backgroundColor: c.bgBase,
            borderTopLeftRadius: 24,
            borderTopRightRadius: 24,
            padding: 18,
            paddingBottom: Math.max(insets.bottom, 16) + 8,
            gap: 12,
            maxHeight: '84%',
            boxShadow: SHADOW.lift,
          }}
        >
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
            <Status kind={cardBadge.kind} text={cardBadge.label} />
            <Pressable
              onPress={onClose}
              hitSlop={10}
              accessibilityRole="button"
              accessibilityLabel={t('photo.close')}
              style={{ width: 34, height: 34, borderRadius: 17, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}
            >
              <Icon name="close" color={c.textPrimary} size={18} />
            </Pressable>
          </View>

          <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ gap: 12 }}>
            {hasPhoto ? (
              <Pressable
                onPress={() => onZoomPhoto(imgUri)}
                accessibilityRole="imagebutton"
                accessibilityLabel={t('photo.open')}
                style={{ width: '100%', height: 220, borderRadius: 18, backgroundColor: '#ffffff', overflow: 'hidden', borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center' }}
              >
                <Image
                  key={`${imgUri}-${step}`}
                  source={{ uri: imgUri }}
                  onError={() => setStep((s) => s + 1)}
                  resizeMode="contain"
                  style={{ width: imgW, height: 220 }}
                  accessibilityIgnoresInvertColors
                />
              </Pressable>
            ) : null}

            <View style={{ gap: 4 }}>
              <Text style={{ ...type.title, color: c.textPrimary }}>{product.name}</Text>
              {subParts.length ? (
                <Text style={{ ...type.body, color: c.textSecondary }}>
                  {subParts.join(' · ')}
                </Text>
              ) : null}
            </View>

            <View style={{ padding: 12, borderRadius: 14, backgroundColor: STATUS[scheme][cardBadge.kind].bg, gap: 4 }}>
              <Text style={{ ...type.bodyStrong, color: STATUS[scheme][cardBadge.kind].fg }}>{v.badge}</Text>
              <Text style={{ ...type.label, color: STATUS[scheme][cardBadge.kind].fg, lineHeight: 18 }}>{v.why}</Text>
            </View>

            {note ? (
              <Text style={{ ...type.body, color: c.textSecondary, lineHeight: 20 }}>{note}</Text>
            ) : null}

            {product.barcode ? (
              <Text style={{ ...type.label, color: c.textTertiary }}>
                {t('org.barcode')}: {product.barcode}
              </Text>
            ) : null}
          </ScrollView>

          <View style={{ gap: 8 }}>
            {onOpenOrg && product.org ? (
              <Pressable
                onPress={() => {
                  tap(10);
                  const orgKey = product.org;
                  const orgTitle = brandTitle || orgKey;
                  onClose();
                  onOpenOrg(orgKey, orgTitle);
                }}
                accessibilityRole="button"
                accessibilityLabel={t('prod.viewAll')}
                style={({ pressed }) => ({
                  height: 46,
                  paddingHorizontal: 16,
                  borderRadius: 999,
                  backgroundColor: c.bgSurface,
                  borderWidth: 1,
                  borderColor: c.borderDefault,
                  flexDirection: 'row',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 8,
                  opacity: dimmed(pressed),
                })}
              >
                <Glyph name="shop" color={c.halalFg} size={18} />
                <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: font.semibold, fontSize: 14.5, color: c.textPrimary }}>
                  {brandTitle ? `${brandTitle} · ${t('prod.viewAll')}` : t('prod.viewAll')}
                </Text>
                <Icon name="chevR" color={c.textSecondary} size={16} />
              </Pressable>
            ) : null}

            <Pressable
              onPress={() => {
                tap(10);
                const q = productAsk(product);
                onClose();
                onAskAi(q);
              }}
              accessibilityRole="button"
              style={({ pressed }) => ({
                height: 48,
                borderRadius: 999,
                backgroundColor: c.halalBg,
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
                opacity: dimmed(pressed),
              })}
            >
              <Glyph name="magic-star" color={c.halalFg} size={18} />
              <Text style={{ fontFamily: font.semibold, fontSize: 15, color: c.halalFg }}>{t('org.askAboutProduct')}</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}
