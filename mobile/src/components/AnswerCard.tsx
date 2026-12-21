import React from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { Icon, IconName } from './Icon';
import type { Colors } from '../theme/tokens';
import type { ShareData } from '../share/shareStore';

// Figma «Жауап карточкасы» (A нұсқасы — статус жолағы). 6 күй, пиксельге-пиксел.
export type Tone = 'halal' | 'warn' | 'expired' | 'haram' | 'doubt' | 'unknown';
export type ERow = { code: string; label: string; tone: Tone };
export type CardModel = {
  title: string;
  subtitle: string;
  imageUrl?: string;
  tone: Tone;
  icon: IconName;
  bannerTitle: string;
  bannerSub: string;
  advice?: string;
  rows?: ERow[];
  buttons?: { label: string; primary: boolean }[];
  share?: ShareData;
};

export type CardActions = { onCopy?: () => void; onUp?: () => void; onDown?: () => void; onShare?: () => void; onReport?: () => void; onLongPress?: (pageY: number) => void };

export function toneColors(c: Colors, tone: Tone): { bg: string; fg: string } {
  switch (tone) {
    case 'halal': return { bg: c.halalBg, fg: c.halalFg };
    case 'warn': return { bg: c.warnBg, fg: c.warnFg };
    case 'expired': return { bg: c.expiredBg, fg: c.expiredFg };
    case 'haram': return { bg: c.haramBg, fg: c.haramFg };
    case 'doubt': return { bg: c.doubtBg, fg: c.doubtFg };
    default: return { bg: c.unknownBg, fg: c.unknownFg };
  }
}

function Head({ m }: { m: CardModel }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View style={{ width: 52, height: 52, borderRadius: 14, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }}>
        {m.imageUrl
          ? <Image source={{ uri: m.imageUrl }} style={{ width: 52, height: 52 }} />
          : <Icon name="image" color={c.textTertiary} size={17.3} />}
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: c.textPrimary }}>{m.title}</Text>
        <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{m.subtitle}</Text>
      </View>
    </View>
  );
}

function Banner({ m }: { m: CardModel }) {
  const { c } = useTheme();
  const { bg, fg } = toneColors(c, m.tone);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: bg }}>
      <View style={{ width: 36, height: 36, borderRadius: 999, backgroundColor: fg, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name={m.icon} color={bg} size={20} />
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: fg }}>{m.bannerTitle}</Text>
        <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: fg }}>{m.bannerSub}</Text>
      </View>
    </View>
  );
}

function Advice({ text }: { text: string }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 14, backgroundColor: c.bgSurface }}>
      <Icon name="flask" color={c.textSecondary} size={16} />
      <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textSecondary }}>{text}</Text>
    </View>
  );
}

function ERows({ rows }: { rows: ERow[] }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 8 }}>
      {rows.map((r, i) => {
        const { bg, fg } = toneColors(c, r.tone);
        return (
          <View key={i} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 14, backgroundColor: c.bgSurface }}>
            <View style={{ paddingVertical: 3, paddingHorizontal: 8, borderRadius: 8, backgroundColor: bg }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: fg }}>{r.code}</Text>
            </View>
            <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textPrimary }}>{r.label}</Text>
          </View>
        );
      })}
    </View>
  );
}

function Buttons({ items }: { items: { label: string; primary: boolean }[] }) {
  const { c } = useTheme();
  // Figma: 175.5 + 8 + 177.5 — бірінші/екінші түйме ені осы қатынаспен.
  const grow = items.length === 2 ? [175.5, 177.5] : [1];
  return (
    <View style={{ flexDirection: 'row', gap: 8 }}>
      {items.map((b, i) => (
        <Pressable
          key={b.label}
          style={{
            flexGrow: grow[i], flexBasis: 0, height: 44, borderRadius: 999, paddingHorizontal: 8,
            alignItems: 'center', justifyContent: 'center',
            backgroundColor: b.primary ? c.brandPrimary : c.bgSurface,
            borderWidth: b.primary ? 0 : 1, borderColor: c.borderDefault,
          }}
        >
          <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: b.primary ? c.textOnBrand : c.textPrimary }}>{b.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export function Actions({ reportLabel, a }: { reportLabel: string; a?: CardActions }) {
  const { c } = useTheme();
  return (
    <View style={{ height: 100, flexDirection: 'row', alignItems: 'center', gap: 22 }}>
      <Pressable onPress={a?.onCopy} hitSlop={10}><Icon name="copy" color={c.textSecondary} size={20} /></Pressable>
      <Pressable onPress={a?.onUp} hitSlop={10}><Icon name="up" color={c.textSecondary} size={20} /></Pressable>
      <Pressable onPress={a?.onDown} hitSlop={10}><Icon name="down" color={c.textSecondary} size={20} /></Pressable>
      <Pressable onPress={a?.onShare} hitSlop={10}><Icon name="share" color={c.textSecondary} size={20} /></Pressable>
      <View style={{ flex: 1 }} />
      <Pressable onPress={a?.onReport} hitSlop={10} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Icon name="flag" color={c.textTertiary} size={14} />
        <Text style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 16, color: c.textTertiary }}>{reportLabel}</Text>
      </Pressable>
    </View>
  );
}

export function AnswerCard({ m, reportLabel, a }: { m: CardModel; reportLabel: string; a?: CardActions }) {
  return (
    <Pressable onLongPress={(e) => a?.onLongPress?.(e.nativeEvent.pageY)} delayLongPress={350} style={{ gap: 14 }}>
      <Head m={m} />
      <Banner m={m} />
      {m.rows ? <ERows rows={m.rows} /> : null}
      {m.advice ? <Advice text={m.advice} /> : null}
      {m.buttons ? <Buttons items={m.buttons} /> : null}
      <Actions reportLabel={reportLabel} a={a} />
    </Pressable>
  );
}
