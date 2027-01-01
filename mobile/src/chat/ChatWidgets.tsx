import React, { useState } from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { dimmed } from '../theme/motion';
import { STATUS } from '../theme/status';
import { t } from '../i18n';
import { Glyph } from '../components/Glyph';
import { Icon } from '../components/Icon';
import { Status } from '../components/Status';
import { ProductList } from '../products/ProductList';
import { tap } from '../places/haptics';
import { cleanBrandTitle } from '../places/detail/model';
import type { ApiComparison, ApiComparisonSide, ApiProduct, ApiXrayItem } from '../api/client';
import type { StatusKind } from '../theme/glyphs';

function sideStatusKind(st: ApiComparisonSide['status']): StatusKind {
  if (st === 'active') return 'active';
  if (st === 'soon') return 'soon';
  if (st === 'expired') return 'expired';
  if (st === 'revoked') return 'stopped';
  return 'none';
}

function sideStatusText(st: ApiComparisonSide['status']): string {
  if (st === 'active') return t('status.active');
  if (st === 'soon') return t('status.soon');
  if (st === 'expired') return t('status.expired');
  if (st === 'revoked') return t('status.stopped');
  return t('status.none');
}

function VsBrandColumn({
  side,
  onOpenOrg,
}: {
  side: ApiComparisonSide;
  onOpenOrg?: (orgKey: string, orgTitle: string) => void;
}) {
  const { c, scheme } = useTheme();
  const [imgErr, setImgErr] = useState(false);
  const title = cleanBrandTitle(side.title) || side.title;
  const navKey = side.org_key || side.id;
  const canOpen = !!navKey && !!onOpenOrg;
  const hasLogo = !!side.logo_url && !imgErr;
  const kind = sideStatusKind(side.status);
  const green = STATUS[scheme].active;
  const danger = STATUS[scheme].haram;
  const counts = side.counts;

  return (
    <Pressable
      disabled={!canOpen}
      onPress={() => {
        if (canOpen) {
          tap(10);
          onOpenOrg!(navKey, title);
        }
      }}
      accessibilityRole={canOpen ? 'button' : undefined}
      accessibilityLabel={title}
      style={({ pressed }) => ({
        flex: 1,
        borderRadius: 14,
        backgroundColor: c.bgBase,
        borderWidth: 1,
        borderColor: c.borderDefault,
        padding: 11,
        gap: 8,
        opacity: canOpen ? dimmed(pressed) : 1,
      })}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 9 }}>
        <View
          style={{
            width: 38,
            height: 38,
            borderRadius: 10,
            overflow: 'hidden',
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: hasLogo ? '#ffffff' : c.bgSurface2,
            borderWidth: 1,
            borderColor: c.borderDefault,
          }}
        >
          {hasLogo ? (
            <Image
              source={{ uri: side.logo_url }}
              onError={() => setImgErr(true)}
              resizeMode="contain"
              style={{ width: 34, height: 34 }}
              accessibilityIgnoresInvertColors
            />
          ) : (
            <Text style={{ fontFamily: font.semibold, fontSize: 15, color: c.textSecondary }}>
              {(title[0] || '?').toUpperCase()}
            </Text>
          )}
        </View>
        <View style={{ flex: 1, gap: 1 }}>
          <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 13.5, lineHeight: 17.5, color: c.textPrimary }}>
            {title}
          </Text>
          {side.kind_label ? (
            <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 11, lineHeight: 14, color: c.textTertiary }}>
              {side.kind_label}
            </Text>
          ) : null}
        </View>
      </View>

      <View style={{ alignSelf: 'flex-start', gap: 3 }}>
        <Status kind={kind} text={sideStatusText(side.status)} />
        {side.cert_until && side.status !== 'revoked' ? (
          <Text style={{ fontFamily: font.regular, fontSize: 11, lineHeight: 14, color: c.textSecondary }}>
            {t('place.until', { d: side.cert_until })}
          </Text>
        ) : null}
      </View>

      {counts && counts.total > 0 ? (
        <View style={{ gap: 4, paddingTop: 4, borderTopWidth: 1, borderTopColor: c.borderDefault }}>
          <Text style={{ fontFamily: font.medium, fontSize: 11.5, lineHeight: 15, color: c.textSecondary }}>
            {t('chat.vsCertCount', { n: `${counts.certified}/${counts.total}` })}
          </Text>
          {side.pure_facility ? (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
              <Glyph name="shield-tick" color={green.icon} size={13} />
              <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.medium, fontSize: 11, lineHeight: 14, color: green.fg }}>
                {t('chat.vsPure')}
              </Text>
            </View>
          ) : counts.pork > 0 ? (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
              <Glyph name="close-circle-bold" color={danger.icon} size={13} />
              <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.medium, fontSize: 11, lineHeight: 14, color: danger.fg }}>
                {t('chat.vsMixed', { n: counts.pork })}
              </Text>
            </View>
          ) : null}
        </View>
      ) : null}

      {canOpen ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 2, marginTop: 'auto' }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 11.5, lineHeight: 15, color: green.fg }}>
            {t('chat.vsOpen')}
          </Text>
          <Icon name="chevR" color={green.fg} size={13} />
        </View>
      ) : null}
    </Pressable>
  );
}

export function VsComparisonCard({
  comparison,
  onOpenOrg,
}: {
  comparison: ApiComparison;
  onOpenOrg?: (orgKey: string, orgTitle: string) => void;
}) {
  const { c } = useTheme();
  return (
    <View
      style={{
        borderRadius: 18,
        backgroundColor: c.bgSurface,
        borderWidth: 1,
        borderColor: c.borderDefault,
        padding: 12,
        gap: 10,
      }}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 2 }}>
        <Glyph name="judge" color={c.textSecondary} size={15} />
        <Text style={{ fontFamily: font.semibold, fontSize: 12.5, lineHeight: 16, color: c.textSecondary }}>
          {t('chat.vsTitle')}
        </Text>
      </View>
      <View style={{ flexDirection: 'row', alignItems: 'stretch', gap: 8 }}>
        <VsBrandColumn side={comparison.left} onOpenOrg={onOpenOrg} />
        <VsBrandColumn side={comparison.right} onOpenOrg={onOpenOrg} />
      </View>
    </View>
  );
}

export function IngredientXrayBar({ items }: { items: ApiXrayItem[] }) {
  const { c, scheme } = useTheme();
  const firstRiskIdx = items.findIndex((x) => x.status === 'haram' || x.status === 'doubtful');
  const [activeIdx, setActiveIdx] = useState<number | null>(firstRiskIdx >= 0 ? firstRiskIdx : 0);
  if (!items.length) return null;

  const paletteOf = (st: ApiXrayItem['status']) => {
    if (st === 'haram') return { pal: STATUS[scheme].haram, glyph: 'close-circle-bold' as const };
    if (st === 'doubtful') return { pal: STATUS[scheme].doubt, glyph: 'danger-bold' as const };
    return { pal: STATUS[scheme].allowed, glyph: 'tick-circle-bold' as const };
  };

  const selected = activeIdx !== null && items[activeIdx] ? items[activeIdx] : null;
  const selectedTheme = selected ? paletteOf(selected.status) : null;

  return (
    <View
      style={{
        borderRadius: 16,
        backgroundColor: c.bgSurface,
        borderWidth: 1,
        borderColor: c.borderDefault,
        padding: 12,
        gap: 10,
      }}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <Glyph name="microscope" color={c.textSecondary} size={15} />
          <Text style={{ fontFamily: font.semibold, fontSize: 12.5, lineHeight: 16, color: c.textSecondary }}>
            {t('chat.xrayTitle')}
          </Text>
        </View>
        <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: font.regular, fontSize: 11, lineHeight: 14, color: c.textTertiary }}>
          {t('chat.xrayHint')}
        </Text>
      </View>

      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        {items.map((it, idx) => {
          const { pal, glyph } = paletteOf(it.status);
          const isOpen = activeIdx === idx;
          return (
            <Pressable
              key={`${it.code || it.title}-${idx}`}
              onPress={() => {
                tap(8);
                setActiveIdx((prev) => (prev === idx ? null : idx));
              }}
              accessibilityRole="button"
              accessibilityState={{ expanded: isOpen }}
              accessibilityLabel={it.title}
              style={({ pressed }) => ({
                flexDirection: 'row',
                alignItems: 'center',
                gap: 5,
                paddingHorizontal: 10,
                paddingVertical: 6,
                borderRadius: 999,
                backgroundColor: pal.bg,
                borderWidth: isOpen ? 1.4 : 1,
                borderColor: isOpen ? pal.fg : 'transparent',
                opacity: dimmed(pressed),
              })}
            >
              <Glyph name={glyph} color={pal.icon} size={13} />
              <Text style={{ fontFamily: font.medium, fontSize: 12, lineHeight: 16, color: pal.fg }}>
                {it.title}
              </Text>
            </Pressable>
          );
        })}
      </View>

      {selected && selectedTheme && selected.summary ? (
        <View
          style={{
            borderRadius: 12,
            backgroundColor: c.bgBase,
            paddingHorizontal: 11,
            paddingVertical: 9,
            borderLeftWidth: 3,
            borderLeftColor: selectedTheme.pal.icon,
            gap: 2,
          }}
        >
          <Text style={{ fontFamily: font.semibold, fontSize: 12.5, lineHeight: 17, color: selectedTheme.pal.fg }}>
            {selected.title}
          </Text>
          <Text style={{ fontFamily: font.regular, fontSize: 12.5, lineHeight: 18, color: c.textPrimary }}>
            {selected.summary}
          </Text>
        </View>
      ) : null}
    </View>
  );
}

export function AlternativesStrip({
  items,
  onPhoto,
  onOpenOrg,
  onSelectProduct,
}: {
  items: ApiProduct[];
  onPhoto: (uri: string) => void;
  onOpenOrg?: (orgKey: string, orgTitle: string) => void;
  onSelectProduct?: (p: ApiProduct) => void;
}) {
  const { scheme } = useTheme();
  const green = STATUS[scheme].active;
  if (!items.length) return null;

  return (
    <View style={{ gap: 7 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 8 }}>
        <Glyph name="shield-tick" color={green.icon} size={15} />
        <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 17, color: green.fg }}>
          {t('chat.altTitle')}
        </Text>
      </View>
      <ProductList
        items={items}
        hideHeader
        onPhoto={onPhoto}
        onOpenOrg={onOpenOrg}
        onSelectProduct={onSelectProduct}
      />
    </View>
  );
}

export function FollowUpChips({
  suggestions,
  onSuggest,
}: {
  suggestions: string[];
  onSuggest?: (q: string) => void;
}) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  if (!suggestions.length || !onSuggest) return null;

  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 7, paddingHorizontal: 4 }}>
      {suggestions.slice(0, 3).map((q) => (
        <Pressable
          key={q}
          onPress={() => {
            tap(8);
            onSuggest(q);
          }}
          accessibilityRole="button"
          accessibilityLabel={q}
          style={({ pressed }) => ({
            flexDirection: 'row',
            alignItems: 'center',
            gap: 6,
            paddingHorizontal: 12,
            paddingVertical: 7,
            borderRadius: 999,
            backgroundColor: pressed ? c.bgSurface2 : c.bgSurface,
            borderWidth: 1,
            borderColor: c.borderDefault,
            maxWidth: '100%',
            opacity: dimmed(pressed),
          })}
        >
          <Glyph name="lamp-charge" color={green.icon} size={13} />
          <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: font.medium, fontSize: 12.5, lineHeight: 17, color: c.textPrimary }}>
            {q}
          </Text>
        </Pressable>
      ))}
    </View>
  );
}
