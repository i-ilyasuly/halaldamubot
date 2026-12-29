import React, { useEffect, useRef, useState } from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { Icon, IconName } from './Icon';
import { t } from '../i18n';
import { useHue } from '../theme/hue';
import { STATUS } from '../theme/status';
import { Status, StatusKind } from './Status';
import type { ShareData } from '../share/shareStore';
import type { PlaceDetail } from '../places/store';
import { type } from '../theme/type';
import { Appear } from './FadeIn';

// Жауап карточкасы: атауы, мәртебе белгісі, бір ауыз түсіндірмесі.
export type Tone = 'halal' | 'warn' | 'expired' | 'haram' | 'doubt' | 'unknown';
export type ERow = { code: string; label: string; tone: Tone };
export type CardModel = {
  title: string;
  subtitle: string;
  imageUrl?: string;
  tone: Tone;
  kind?: StatusKind;   // мәртебе белгісі
  bannerTitle: string; // көшіргенде, бөліскенде жазылатын сөзі
  bannerSub: string;
  advice?: string;
  rows?: ERow[];
  buttons?: { label: string; primary: boolean }[];
  share?: ShareData;
  place?: PlaceDetail; // «2GIS» батырмасы осы жерге апарады
};

export type CardActions = { onCopy?: () => void; onUp?: () => void; onDown?: () => void; onShare?: () => void; onReport?: () => void; onMore?: (pageY: number) => void; onButton?: (label: string) => void; picked?: 'up' | 'down' };

/** Мәртебесі бөлек жазылмаған жерде (бұрын сақталған карточка, тізім) реңінен табылады. */
export const kindOf = (tone: Tone, additive = false): StatusKind =>
  tone === 'halal' ? (additive ? 'allowed' : 'active') : tone === 'warn' ? 'soon' : tone === 'haram' ? (additive ? 'haram' : 'stopped') : tone === 'unknown' ? 'none' : tone;

function Head({ m }: { m: CardModel }) {
  const { c } = useTheme();
  const [imgErr, setImgErr] = useState(false);
  const hasImg = !!m.imageUrl && !imgErr;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View style={{
        width: 46, height: 46, borderRadius: 12,
        backgroundColor: hasImg ? '#ffffff' : c.bgSurface2,
        borderWidth: hasImg ? 1 : 0, borderColor: c.borderDefault,
        padding: hasImg ? 3 : 0,
        alignItems: 'center', justifyContent: 'center', overflow: 'hidden',
      }}>
        {hasImg
          ? <Image source={{ uri: m.imageUrl }} onError={() => setImgErr(true)} resizeMode="contain" style={{ width: '100%', height: '100%' }} accessibilityIgnoresInvertColors />
          : <Icon name="image" color={c.textTertiary} size={18} />}
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ ...type.heading, color: c.textPrimary }}>{m.title}</Text>
        {m.subtitle ? <Text style={{ ...type.label, color: c.textSecondary }}>{m.subtitle}</Text> : null}
      </View>
    </View>
  );
}

function Verdict({ m }: { m: CardModel }) {
  const { c } = useTheme();
  // Ескі чаттардағы карточкада kind жоқ: қоспаның бөлісу дерегі болмайды, мекеме «Тоқтатылған» болса, батырмасы бар.
  const kind = m.kind ?? kindOf(m.tone, !!m.rows || (!m.share && !m.buttons && m.tone !== 'expired'));
  return (
    <View style={{ gap: 6 }}>
      <Status big kind={kind} />
      {m.bannerSub || kind === 'stopped'
        ? <Text style={{ ...type.body, color: c.textSecondary }}>{kind === 'stopped' ? t('card.revokedSub') : m.bannerSub}</Text>
        : null}
    </View>
  );
}

function Advice({ text }: { text: string }) {
  const { c } = useTheme();
  const hue = useHue();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 12, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault }}>
      <View style={{ marginTop: 1 }}><Icon name="lamp" color={hue('lamp', c.textSecondary)} size={16} /></View>
      <Text style={{ flex: 1, ...type.label, color: c.textSecondary }}>{text}</Text>
    </View>
  );
}

function ERows({ rows }: { rows: ERow[] }) {
  const { c, scheme } = useTheme();
  return (
    <View style={{ gap: 8 }}>
      {rows.map((r, i) => {
        const { bg, fg } = STATUS[scheme][kindOf(r.tone, true)];
        return (
          <View key={i} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, paddingHorizontal: 12, borderRadius: 12, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault }}>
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
            backgroundColor: b.primary ? c.tonalBg : c.bgBase,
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
  const hue = useHue();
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
      {/* Белгіше серпілмейді: түсі не өзі жұмсақ ауысады. Әр жауапта қайталанатындықтан сұр тұрады, басылғанда боялады. */}
      <Appear key={`${done}${active}`} on={done || !!active}>
        <Icon name={done ? 'ok' : icon} color={done ? hue('ok', c.brandPrimary) : active ? hue(icon, c.brandPrimary) : c.textTertiary} size={17} />
      </Appear>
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
  const { c } = useTheme();
  return (
    <View style={{ gap: 8 }}>
      <View style={{ gap: 12, padding: 14, borderRadius: 16, backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault }}>
        <Head m={m} />
        <Verdict m={m} />
        {m.rows ? <ERows rows={m.rows} /> : null}
        {m.advice ? <Advice text={m.advice} /> : null}
        {m.buttons ? <Buttons items={m.buttons} onPress={a?.onButton} /> : null}
      </View>
      <View style={{ paddingHorizontal: 8 }}>
        <Actions a={a} />
      </View>
    </View>
  );
}
