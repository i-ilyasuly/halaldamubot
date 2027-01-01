import React from 'react';
import { Image, Text, View } from 'react-native';
import { RichText } from '../chat/RichText';
import { BUBBLE, BubbleText } from '../components/ChatThread';
import { Icon, IconName } from '../components/Icon';
import { t } from '../i18n';
import { rowAddress } from '../places/address';
import { ListCard } from '../places/ListCard';
import { useHue } from '../theme/hue';
import { SHADOW } from '../theme/shadow';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';

// «Көрініс» бетіндегі жай көрініс үлгісі: тірі чат емес — сұрау жібермейді, анимация ойнатпайды,
// тек таңдалған түс, мәтін өлшемі мен қар күйін бірден көрсетеді.
const SAMPLE = {
  title: '«Bahandi»',
  date_end: '24.08.2027',
  address: 'Қарағанды, Бұқар Жырау даңғ., 53/8',
  image_url: 'https://halaldamu.kz/wp-content/uploads/2026/01/5f709d048001a342707213-1.png',
} as const;

const PAD = 14, HEAD = 52, BAR = 44;
const SNOW_INK = { light: '#86aed6', dark: '#ffffff' } as const;
const CRYSTAL = require('../../assets/snow/crystal.png');
// Қар қосулы кездегі қозғалыссыз кристалдар (тек декоративті көрініс).
const FLAKES: readonly { top: `${number}%`; left: `${number}%`; size: number; opacity: number; rot: string }[] = [
  { top: '12%', left: '16%', size: 10, opacity: 0.5, rot: '12deg' },
  { top: '18%', left: '68%', size: 8, opacity: 0.4, rot: '38deg' },
  { top: '28%', left: '84%', size: 11, opacity: 0.5, rot: '22deg' },
  { top: '36%', left: '9%', size: 9, opacity: 0.42, rot: '50deg' },
  { top: '52%', left: '90%', size: 8, opacity: 0.35, rot: '18deg' },
  { top: '64%', left: '12%', size: 10, opacity: 0.45, rot: '30deg' },
  { top: '76%', left: '78%', size: 9, opacity: 0.4, rot: '42deg' },
  { top: '80%', left: '28%', size: 7, opacity: 0.35, rot: '8deg' },
];

function Knob({ icon, color, size = 18 }: { icon: IconName; color: string; size?: number }) {
  const { c } = useTheme();
  return (
    <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={icon} color={color} size={size} />
    </View>
  );
}

export function Sample({ snow }: { snow: boolean }) {
  const { c, scheme } = useTheme();
  const hue = useHue();
  const html = `<p>${t('look.active', { d: SAMPLE.date_end })}</p><p>Дереккөз: <a href="https://halaldamu.kz">${t('look.src')}</a></p>`;

  return (
    <View
      pointerEvents="none"
      accessible
      accessibilityRole="image"
      accessibilityLabel={`${t('look.q')} — ${SAMPLE.title}`}
      style={{ borderRadius: 28, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgBase, overflow: 'hidden' }}
    >
      <View style={{ height: HEAD, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Knob icon="menu" color={c.iconMenu} />
        <View style={{ flex: 1 }} />
        <Knob icon={snow ? 'snow' : 'snowoff'} color={snow ? c.blue : c.textTertiary} />
        <Knob icon="newchat" color={hue('newchat', c.iconMenu)} />
      </View>

      <View style={{ paddingHorizontal: PAD, paddingBottom: 14, gap: 12 }}>
        <View style={{ alignSelf: 'flex-end', maxWidth: '82%', borderRadius: BUBBLE.radius, backgroundColor: c.bubbleUser }}>
          <BubbleText text={t('look.q')} />
        </View>
        <RichText html={html} />
        <ListCard
          n={1}
          item={{
            title: SAMPLE.title,
            sub: rowAddress(SAMPLE.address),
            kind: 'active',
            place: { image: SAMPLE.image_url, until: t('place.until', { d: SAMPLE.date_end }) },
          }}
        />
      </View>

      <View style={{ height: BAR, marginHorizontal: 12, borderRadius: BAR / 2, backgroundColor: scheme === 'dark' ? c.bgSurface : c.bgBase, boxShadow: SHADOW.bar, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 7, gap: 9 }}>
        <View style={{ width: 30, height: 30, borderRadius: 15, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="plus" color={c.iconPlus} size={17} />
        </View>
        <Text numberOfLines={1} style={{ flex: 1, ...type.body, color: c.textTertiary }}>{t('chat.placeholder')}</Text>
        <View style={{ width: 30, height: 30, borderRadius: 15, backgroundColor: c.brandSoft, alignItems: 'center', justifyContent: 'center', opacity: 0.6 }}>
          <Icon name="arrowup" color={c.brandSoftFg} size={16} />
        </View>
      </View>
      <View style={{ height: 12 }} />

      {snow ? (
        <View pointerEvents="none" style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
          {FLAKES.map((f, i) => (
            <Image
              key={i}
              source={CRYSTAL}
              fadeDuration={0}
              style={{
                position: 'absolute',
                top: f.top,
                left: f.left,
                width: f.size,
                height: f.size,
                opacity: f.opacity,
                tintColor: SNOW_INK[scheme],
                transform: [{ rotate: f.rot }],
              }}
            />
          ))}
        </View>
      ) : null}
    </View>
  );
}
