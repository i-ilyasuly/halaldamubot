import React from 'react';
import { Text, View } from 'react-native';
import { Glyph } from '../components/Glyph';
import { STATUS_GLYPH, StatusKind } from '../theme/glyphs';
import { STATUS } from '../theme/status';
import { colors, ColorScheme } from '../theme/tokens';
import { font } from '../theme/fonts';
import { TAG, TAG_ON, tagOf, TagSide } from './tags';

/** Атауы жазылатын мәртебелер. Мерзімі өткені мен тоқтатылғаны иконка күйінде тұрады (Патша, 2026-12-28). */
export const NAMED: ReadonlySet<StatusKind> = new Set<StatusKind>(['active', 'soon']);
// Таңдалған белгі тұтас боялады: ақ жазу анық оқылуы үшін күндізгі түсі қоюырақ.
const SOLID: Record<ColorScheme, Partial<Record<StatusKind, string>>> = {
  light: { active: colors.light.brandPrimary, soon: colors.light.warnFg },
  dark: {},
};

/**
 * Картадағы мәртебе белгісі: «Белсенді» сөзінің орнында мекеменің аты. Өлшемі алдын ала есептелген (tags.ts):
 * иконкасының ортасы дәл мекеменің орнына түседі. Телефон оны сурет қылып бір рет салады, сондықтан көлеңкесі жоқ. Жиегінде сызық та жоқ (Патша, 2026-12-29).
 */
export const Tag = React.memo(function Tag({ title, kind, scheme, on, side = 'right' }: { title: string; kind: StatusKind; scheme: ColorScheme; on?: boolean; side?: TagSide }) {
  const size = on ? TAG_ON : TAG, { text, w } = tagOf(title, on), look = STATUS[scheme][kind];
  const paper = colors[scheme].bgBase;
  const [bg, icon, fg] = on ? [SOLID[scheme][kind] ?? look.icon, paper, paper] : [look.bg, look.icon, look.fg];
  const lead = size.at - size.icon / 2, left = side === 'left';
  return (
    <View
      style={{
        width: w,
        height: size.h,
        flexDirection: left ? 'row-reverse' : 'row',
        alignItems: 'center',
        gap: size.gap,
        borderRadius: size.h / 2,
        backgroundColor: bg,
        ...(left ? { paddingRight: lead } : { paddingLeft: lead }),
        ...(on
          ? {
              shadowColor: '#000000',
              shadowOffset: { width: 0, height: 6 },
              shadowOpacity: scheme === 'dark' ? 0.45 : 0.24,
              shadowRadius: 8,
              elevation: 7,
            }
          : null),
      }}
    >
      <Glyph name={STATUS_GLYPH[kind]} color={icon} size={size.icon} />
      <Text numberOfLines={1} allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: size.font, lineHeight: size.font + 5, color: fg }}>{text}</Text>
    </View>
  );
});
