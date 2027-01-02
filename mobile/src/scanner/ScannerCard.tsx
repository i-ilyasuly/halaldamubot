import React from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { Key, t } from '../i18n';
import type { ApiItem, ApiProduct } from '../api/client';
import type { StatusKind } from '../theme/glyphs';
import { Icon } from '../components/Icon';
import { Status } from '../components/Status';
import { toCardModel } from '../components/cardModel';
import { productAsk, productView } from '../products/model';
import { ProductBadge, ProductPhoto } from '../products/ProductList';
import { savedStore, useSaved } from '../saved/savedStore';
import { scanColors, scanTone, ScanTone } from './scanTheme';

export type Found = {
  tone: ScanTone;
  item?: ApiItem & { image_url?: string };
  product?: ApiProduct;
  alternatives?: ApiProduct[];
  why?: Key;
  whyText?: string;
  title?: string;
  subtitle?: string;
  askQuery?: string;
  photoB64?: string;
  canSnap?: boolean;
  isQr?: boolean;
  error?: boolean;
  brand?: boolean;
  label?: Key;
  text?: string;
  hidden?: boolean;
};

const LABEL: Record<ScanTone, Key> = {
  searching: 'scan.searching',
  halal: 'scan.maybeHalal',
  soon: 'scan.soon',
  expired: 'scan.expired',
  haram: 'scan.haram',
  missing: 'scan.notFound',
};

export const labelFor = (f?: Found): string =>
  f?.text ?? t(f?.label ?? (f?.error ? 'scan.error' : LABEL[f?.tone ?? 'searching']));

export const hasCard = (f?: Found): boolean =>
  !!f && !f.hidden && f.tone !== 'searching' && !!(f.product || f.item || f.title || f.whyText || f.why);

const statusOfTone = (tone: ScanTone): StatusKind =>
  tone === 'halal' ? 'active' : tone === 'soon' ? 'doubt' : tone === 'expired' ? 'expired' : tone === 'haram' ? 'haram' : 'none';

const answerTone = (tone: ScanTone): 'halal' | 'warn' | 'expired' | 'haram' | 'doubt' | 'unknown' =>
  tone === 'halal' ? 'halal' : tone === 'soon' ? 'doubt' : tone === 'expired' ? 'expired' : tone === 'haram' ? 'haram' : 'unknown';

export function ScannerCard({
  f,
  narrow,
  width,
  num,
  onAsk,
  onCheckPhoto,
  onSelectProduct,
  onOpenOrg,
  onDismiss,
}: {
  f: Found;
  narrow: boolean;
  width: number;
  num?: number;
  onAsk: (q: string) => void;
  onCheckPhoto?: () => void;
  onSelectProduct?: (p: ApiProduct) => void;
  onOpenOrg?: (id: string, title: string) => void;
  onDismiss?: () => void;
}) {
  const { c, scheme } = useTheme();
  const saved = useSaved();
  const sc = scanColors[scheme];
  const haram = f.tone === 'haram';

  const saveKey = f.product ? `prod|${f.product.id}` : f.item ? `place|${f.item.id}` : null;
  const isSaved = !!saveKey && saved.some((x) => x.key === saveKey);
  const toggleSave = () => {
    if (!saveKey) return;
    if (isSaved) { savedStore.remove(saveKey); return; }
    if (f.product) {
      const v = productView(f.product);
      savedStore.add({ key: saveKey, group: 'product', title: f.product.name, sub: f.product.org_title, badge: v.short, tone: answerTone(f.tone), kind: v.kind });
    } else if (f.item) {
      const m = toCardModel(f.item);
      const sub = f.item.kind === 'company' ? (f.item.address || f.item.region) : f.item.name;
      savedStore.add({ key: saveKey, group: 'place', title: m.title, sub, badge: labelFor(f), tone: answerTone(f.tone), kind: m.kind });
    }
  };

  const askText = f.askQuery ?? (f.product ? productAsk(f.product) : f.item?.title ?? f.title ?? '');
  const box = {
    width,
    padding: 12,
    gap: 8,
    borderRadius: 18,
    backgroundColor: c.bgBase,
    borderWidth: haram ? 1.5 : 0,
    borderColor: haram ? scanTone.haram : 'transparent',
    boxShadow: `0px 4px 14px ${sc.cardShadow}`,
  } as const;

  const badge = num ? (
    <View style={{ width: 20, height: 20, borderRadius: 10, backgroundColor: scanTone[f.tone], alignItems: 'center', justifyContent: 'center' }}>
      <Text allowFontScaling={false} style={{ ...type.microStrong, color: sc.badgeText[f.tone] }}>{num}</Text>
    </View>
  ) : null;

  const headerRight = (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
      {saveKey ? (
        <Pressable onPress={toggleSave} accessibilityRole="button" accessibilityLabel={t(isSaved ? 'map.saved' : 'map.save')} hitSlop={8}
          style={({ pressed }) => ({ width: 28, height: 28, borderRadius: 14, backgroundColor: isSaved ? c.brandSoft : c.bgSurface, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.65 : 1 })}>
          <Icon name="bookmark" color={isSaved ? c.brandSoftFg : c.textSecondary} size={15} />
        </Pressable>
      ) : null}
      {onDismiss ? (
        <Pressable onPress={onDismiss} accessibilityRole="button" accessibilityLabel={t('map.clear')} hitSlop={8}
          style={({ pressed }) => ({ width: 28, height: 28, borderRadius: 14, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.65 : 1 })}>
          <Icon name="close" color={c.textSecondary} size={15} />
        </Pressable>
      ) : null}
    </View>
  );

  const altsStrip = f.alternatives?.length ? (
    <View style={{ gap: 5, paddingTop: 2 }}>
      <Text style={{ ...type.microStrong, color: scanTone.halal }}>{t('chat.altTitle')}</Text>
      <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
        {f.alternatives.slice(0, 3).map((alt) => (
          <Pressable
            key={alt.id}
            onPress={() => onSelectProduct?.(alt)}
            accessibilityRole="button"
            style={({ pressed }) => ({
              flexDirection: 'row',
              alignItems: 'center',
              gap: 5,
              paddingVertical: 4,
              paddingHorizontal: 8,
              borderRadius: 10,
              backgroundColor: c.brandSoft,
              maxWidth: '100%',
              opacity: pressed ? 0.72 : 1,
            })}
          >
            <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: scanTone.halal }} />
            <Text numberOfLines={1} style={{ ...type.microStrong, color: c.brandSoftFg, maxWidth: narrow ? 110 : 165 }}>
              {alt.name}
            </Text>
          </Pressable>
        ))}
      </View>
    </View>
  ) : null;

  const actions = (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
      {onCheckPhoto && (f.photoB64 || f.canSnap) ? (
        <Pressable onPress={onCheckPhoto} accessibilityRole="button"
          style={({ pressed }) => ({ flex: 1, minWidth: 120, height: 34, paddingHorizontal: 10, borderRadius: 10, backgroundColor: haram ? scanTone.haram : scanTone.halal, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, opacity: pressed ? 0.8 : 1 })}>
          <Icon name="cam24" color="#ffffff" size={15} />
          <Text numberOfLines={1} style={{ ...type.labelStrong, color: '#ffffff' }}>{t(f.photoB64 ? 'scan.checkPhoto' : 'scan.snapAi')}</Text>
        </Pressable>
      ) : null}
      {askText ? (
        <Pressable onPress={() => onAsk(askText)} accessibilityRole="button"
          style={({ pressed }) => ({ flex: onCheckPhoto && (f.photoB64 || f.canSnap) ? 0 : 1, height: 34, paddingHorizontal: 12, borderRadius: 10, backgroundColor: c.bgSurface, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, opacity: pressed ? 0.7 : 1 })}>
          <Text numberOfLines={1} style={{ ...type.labelStrong, color: c.textPrimary }}>{t('scan.ask')}</Text>
          <Icon name="chevR" color={c.textSecondary} size={14} />
        </Pressable>
      ) : null}
    </View>
  );

  if (f.product) {
    const v = productView(f.product);
    return (
      <View style={box}>
        <Pressable
          disabled={!onSelectProduct}
          onPress={() => onSelectProduct?.(f.product!)}
          style={{ flexDirection: narrow ? 'column' : 'row', gap: narrow ? 8 : 12, alignItems: narrow ? 'flex-start' : 'center' }}
        >
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', ...(narrow ? { alignSelf: 'stretch' } : {}) }}>
            <View style={{ position: 'relative' }}>
              <ProductPhoto url={f.product.photos[0]} size={narrow ? 48 : 64} />
              {badge ? <View style={{ position: 'absolute', left: -4, top: -4 }}>{badge}</View> : null}
            </View>
            {narrow ? headerRight : null}
          </View>
          <View style={{ gap: 4, ...(narrow ? { alignSelf: 'stretch' } : { flex: 1 }) }}>
            <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 6 }}>
              <Text numberOfLines={2} style={{ flex: 1, ...type.bodyStrong, color: c.textPrimary }}>{f.product.name}</Text>
              {!narrow ? headerRight : null}
            </View>
            <ProductBadge v={v} short={narrow} />
            <Text numberOfLines={narrow ? 4 : 3} style={{ ...type.micro, color: c.textSecondary }}>{f.whyText ?? v.why}</Text>
            {f.subtitle ? <Text numberOfLines={1} style={{ ...type.micro, color: c.textTertiary }}>{f.subtitle}</Text> : null}
          </View>
        </Pressable>
        {altsStrip}
        {actions}
      </View>
    );
  }

  if (f.item) {
    const item = f.item;
    const m = toCardModel(item);
    const kind: StatusKind = f.tone === 'haram' ? 'haram' : f.why ? (f.tone === 'expired' ? 'expired' : 'doubt') : m.kind ?? 'none';
    const logo = narrow ? 40 : 52;
    return (
      <View style={box}>
        <Pressable
          disabled={!onOpenOrg || item.kind !== 'company'}
          onPress={() => { if (item.kind === 'company') onOpenOrg?.(item.id, m.title); }}
          style={{ flexDirection: narrow ? 'column' : 'row', gap: narrow ? 8 : 12, alignItems: narrow ? 'flex-start' : 'center' }}
        >
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', ...(narrow ? { alignSelf: 'stretch' } : {}) }}>
            <View style={{ position: 'relative' }}>
              {item.image_url ? <Image source={{ uri: item.image_url }} resizeMode="contain" style={{ width: logo, height: logo, borderRadius: 12, backgroundColor: '#ffffff' }} />
                : <View style={{ width: logo, height: logo, borderRadius: 12, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}><Icon name={f.isQr ? 'qr' : 'store'} color={c.textTertiary} size={22} /></View>}
              {badge ? <View style={{ position: 'absolute', left: -4, top: -4 }}>{badge}</View> : null}
            </View>
            {narrow ? headerRight : null}
          </View>
          <View style={{ gap: 4, ...(narrow ? { alignSelf: 'stretch' } : { flex: 1 }) }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <Text numberOfLines={1} style={{ flex: 1, ...type.chatStrong, color: c.textPrimary }}>{m.title}</Text>
              {!narrow ? headerRight : null}
            </View>
            <Status kind={kind} text={labelFor(f)} />
            <Text numberOfLines={narrow ? 4 : 3} style={{ ...type.micro, color: haram ? scanTone.haram : c.textSecondary }}>
              {f.whyText ?? t(f.why ?? (f.isQr ? 'scan.qrFound' : f.brand ? 'scan.brandOnly' : 'scan.possible'))}
            </Text>
            {f.subtitle ? <Text numberOfLines={1} style={{ ...type.micro, color: c.textTertiary }}>{f.subtitle}</Text> : null}
          </View>
        </Pressable>
        {altsStrip}
        {actions}
      </View>
    );
  }

  // Базада жоқ, құрам жағы, OpenFoodFacts, күмәнді логотип не харам ескерту карточкасы.
  const kind = statusOfTone(f.tone);
  return (
    <View style={box}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 10 }}>
        <View style={{ width: 40, height: 40, borderRadius: 12, backgroundColor: sc.marker[f.tone], alignItems: 'center', justifyContent: 'center' }}>
          {badge ?? <Icon name={f.isQr ? 'qr' : haram ? 'alert' : 'store'} color={scanTone[f.tone]} size={20} />}
        </View>
        <View style={{ flex: 1, gap: 4 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            <Text numberOfLines={1} style={{ flex: 1, ...type.bodyStrong, color: c.textPrimary }}>{f.title || labelFor(f)}</Text>
            {headerRight}
          </View>
          <Status kind={kind} text={labelFor(f)} />
          {f.whyText || f.why ? (
            <Text numberOfLines={4} style={{ ...type.micro, color: haram ? scanTone.haram : c.textSecondary }}>{f.whyText ?? t(f.why!)}</Text>
          ) : null}
          {f.subtitle ? <Text numberOfLines={1} style={{ ...type.micro, color: c.textTertiary }}>{f.subtitle}</Text> : null}
        </View>
      </View>
      {altsStrip}
      {actions}
    </View>
  );
}
