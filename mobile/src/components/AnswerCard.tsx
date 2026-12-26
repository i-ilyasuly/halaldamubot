import React, { useEffect, useRef, useState } from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import Animated from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { Icon, IconName } from './Icon';
import { t } from '../i18n';
import type { Colors } from '../theme/tokens';
import type { ShareData } from '../share/shareStore';
import type { PlaceDetail } from '../places/store';
import { type } from '../theme/type';
import { show } from '../theme/motion';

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
  place?: PlaceDetail; // «2GIS» батырмасы осы жерге апарады
};

export type CardActions = { onCopy?: () => void; onUp?: () => void; onDown?: () => void; onShare?: () => void; onReport?: () => void; onMore?: (pageY: number) => void; onButton?: (label: string) => void; picked?: 'up' | 'down' };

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
      <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }}>
        {m.imageUrl
          ? <Image source={{ uri: m.imageUrl }} style={{ width: 44, height: 44 }} />
          : <Icon name="image" color={c.textTertiary} size={17.3} />}
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ ...type.heading, color: c.textPrimary }}>{m.title}</Text>
        <Text style={{ ...type.label, color: c.textSecondary }}>{m.subtitle}</Text>
      </View>
    </View>
  );
}

function Banner({ m }: { m: CardModel }) {
  const { c } = useTheme();
  const { bg, fg } = toneColors(c, m.tone);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 12, backgroundColor: bg }}>
      <View style={{ width: 30, height: 30, borderRadius: 999, backgroundColor: fg, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name={m.icon} color={bg} size={17} />
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ ...type.heading, color: fg }}>{m.bannerTitle}</Text>
        <Text style={{ ...type.label, color: fg }}>{m.bannerSub}</Text>
      </View>
    </View>
  );
}

function Advice({ text }: { text: string }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 14, backgroundColor: c.bgSurface }}>
      <Icon name="flask" color={c.textSecondary} size={16} />
      <Text style={{ flex: 1, ...type.label, color: c.textSecondary }}>{text}</Text>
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
              <Text style={{ ...type.labelStrong, color: fg }}>{r.code}</Text>
            </View>
            <Text style={{ flex: 1, ...type.label, color: c.textPrimary }}>{r.label}</Text>
          </View>
        );
      })}
    </View>
  );
}

function Buttons({ items, onPress }: { items: { label: string; primary: boolean }[]; onPress?: (label: string) => void }) {
  const { c } = useTheme();
  // Figma: 175.5 + 8 + 177.5 — бірінші/екінші түйме ені осы қатынаспен.
  const grow = items.length === 2 ? [175.5, 177.5] : [1];
  return (
    <View style={{ flexDirection: 'row', gap: 8 }}>
      {items.map((b, i) => (
        <Pressable
          key={b.label}
          onPress={() => onPress?.(b.label)}
          style={{
            flexGrow: grow[i], flexBasis: 0, height: 38, borderRadius: 999, paddingHorizontal: 8,
            alignItems: 'center', justifyContent: 'center',
            backgroundColor: b.primary ? c.tonalBg : c.bgSurface,
            borderWidth: b.primary ? 0 : 1, borderColor: c.borderDefault,
          }}
        >
          <Text style={{ ...type.bodyStrong, color: b.primary ? c.tonalFg : c.textPrimary }}>{b.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

function ActionButton({ icon, label, on, onAt, active }: { icon: IconName; label: string; on?: () => void; onAt?: (pageY: number) => void; active?: boolean }) {
  const { c } = useTheme();
  const [done, setDone] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const press = () => {
    if (icon === 'copy') { // көшірілгені белгішенің өзінен көрінеді
      setDone(true);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setDone(false), 1200);
    }
    on?.();
  };
  return (
    <Pressable onPress={(e) => { press(); onAt?.(e.nativeEvent.pageY); }} hitSlop={6} accessibilityRole="button" accessibilityLabel={label}
      style={({ pressed }) => ({ width: 32, height: 32, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
      {/* Белгіше серпілмейді: түсі не өзі жұмсақ ауысады. */}
      <Animated.View key={`${done}${active}`} entering={done || active ? show : undefined}>
        <Icon name={done ? 'ok' : icon} color={active || done ? c.brandPrimary : c.textTertiary} size={17} />
      </Animated.View>
    </Pressable>
  );
}

export function Actions({ a }: { a?: CardActions }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4, marginLeft: -7 }}>
      <ActionButton icon="copy" label={t('menu.copy')} on={a?.onCopy} />
      <ActionButton icon="up" label={t('menu.good')} on={a?.onUp} active={a?.picked === 'up'} />
      <ActionButton icon="down" label={t('menu.bad')} on={a?.onDown} active={a?.picked === 'down'} />
      <ActionButton icon="share" label={t('menu.share')} on={a?.onShare} />
      <ActionButton icon="dots" label={t('menu.more')} onAt={a?.onMore} />
    </View>
  );
}

export function AnswerCard({ m, a }: { m: CardModel; a?: CardActions }) {
  return (
    <View style={{ gap: 10 }}>
      <Head m={m} />
      <Banner m={m} />
      {m.rows ? <ERows rows={m.rows} /> : null}
      {m.advice ? <Advice text={m.advice} /> : null}
      {m.buttons ? <Buttons items={m.buttons} onPress={a?.onButton} /> : null}
      <Actions a={a} />
    </View>
  );
}
