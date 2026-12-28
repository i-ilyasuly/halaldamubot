import React, { useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t } from '../i18n';
import { Icon } from '../components/Icon';
import { toneColors } from '../components/AnswerCard';
import { OutlineButton } from '../places/PlacesParts';
import type { ApiProduct } from '../api/client';
import { photo, productNote, productSub, productView, ProductView } from './model';

const FIRST = 4; // одан көбі «Тағы N» арқылы ашылады
const PHOTO = 64;

export function ProductBadge({ v, short }: { v: ProductView; short?: boolean }) {
  const { c } = useTheme();
  const { bg, fg } = toneColors(c, v.tone);
  return (
    <View style={{ alignSelf: 'flex-start', maxWidth: '100%', flexDirection: 'row', alignItems: 'center', gap: 4, paddingVertical: 3, paddingLeft: 8, paddingRight: 10, borderRadius: 999, backgroundColor: bg }}>
      {v.icon ? <Icon name={v.icon} color={fg} size={12} /> : null}
      <Text numberOfLines={1} style={{ ...type.labelStrong, color: fg, flexShrink: 1 }}>{short ? v.short : v.badge}</Text>
    </View>
  );
}

/** Тауардың суреті. Ақ фонда тұрады: қаптама суреттерінің көбі ақ фонда түсірілген. Жоқ болса не ашылмаса, бос белгі. */
export function ProductPhoto({ url, size, onPress }: { url?: string; size: number; onPress?: () => void }) {
  const { c } = useTheme();
  const [bad, setBad] = useState(false);
  const has = !!url && !bad;
  return (
    <Pressable disabled={!has || !onPress} onPress={onPress} accessibilityRole="imagebutton" accessibilityLabel={t('photo.open')}
      style={{ width: size, height: size, borderRadius: 12, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', backgroundColor: has ? '#ffffff' : c.bgSurface2 }}>
      {has ? <Image source={{ uri: photo(url, 320) }} onError={() => setBad(true)} resizeMode="contain" style={{ width: size, height: size }} accessibilityIgnoresInvertColors />
        : <Icon name="image" color={c.textTertiary} size={18} />}
    </Pressable>
  );
}

function ProductRow({ p, only, onPhoto }: { p: ApiProduct; only: boolean; onPhoto: (uri: string) => void }) {
  const { c } = useTheme();
  const [open, setOpen] = useState(only);
  const v = productView(p);
  const note = productNote(p);
  const big = (url: string) => () => onPhoto(photo(url, 1080));
  return (
    <Pressable onPress={() => setOpen((x) => !x)} accessibilityRole="button" accessibilityState={{ expanded: open }}
      style={({ pressed }) => ({ padding: 10, gap: 10, borderRadius: 14, backgroundColor: pressed ? c.bgSurface2 : c.bgSurface })}>
      <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center' }}>
        <ProductPhoto url={p.photos[0]} size={PHOTO} onPress={p.photos[0] ? big(p.photos[0]) : undefined} />
        <View style={{ flex: 1, gap: 4 }}>
          <Text numberOfLines={open ? undefined : 2} style={{ ...type.bodyStrong, color: c.textPrimary }}>{p.name}</Text>
          <Text numberOfLines={1} style={{ ...type.label, color: c.textSecondary }}>{productSub(p)}</Text>
          <ProductBadge v={v} />
        </View>
      </View>
      {open ? (
        <View style={{ gap: 8 }}>
          <Text style={{ ...type.label, color: c.textSecondary }}>{v.why}</Text>
          {note ? <Text style={{ ...type.label, color: c.textSecondary }}>{note}</Text> : null}
          {p.photos.length > 1 ? (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
              {p.photos.slice(1).map((u) => <ProductPhoto key={u} url={u} size={72} onPress={big(u)} />)}
            </ScrollView>
          ) : null}
        </View>
      ) : null}
    </Pressable>
  );
}

/** Сұралған тауарлар: суреті, мекемесі, мәртебесі. Басқанда неге солай екені мен қалған суреттері ашылады. */
export function ProductList({ items, onPhoto }: { items: ApiProduct[]; onPhoto: (uri: string) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, items.length <= FIRST + 1 ? items.length : FIRST);
  return (
    <View style={{ gap: 6 }}>
      {shown.map((p) => <ProductRow key={p.id} p={p} only={items.length === 1} onPhoto={onPhoto} />)}
      {shown.length < items.length ? <OutlineButton small label={t('place.more', { n: items.length - shown.length })} onPress={() => setAll(true)} /> : null}
    </View>
  );
}
