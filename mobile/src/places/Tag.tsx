import React from 'react';
import { Text, View } from 'react-native';
import { Glyph } from '../components/Glyph';
import { STATUS_GLYPH, StatusKind } from '../theme/glyphs';
import { STATUS } from '../theme/status';
import { ColorScheme } from '../theme/tokens';
import { font } from '../theme/fonts';
import { Side, TAG, TAG_ON, tagOf } from './tags';

/** Атауы жазылатын мәртебелер. Мерзімі өткені мен тоқтатылғаны иконка күйінде тұрады (Патша, 2026-12-28). */
export const NAMED: ReadonlySet<StatusKind> = new Set<StatusKind>(['active', 'soon']);
// Таңдалған белгі тұтас боялады: ақ жазу анық оқылуы үшін күндізгі түсі қоюырақ.
const SOLID: Record<ColorScheme, Partial<Record<StatusKind, string>>> = { light: { active: '#1f7a3e', soon: '#946b00' }, dark: {} };

/**
 * Картадағы мәртебе белгісі: «Белсенді» сөзінің орнында мекеменің аты. Өлшемі алдын ала есептелген (tags.ts):
 * иконкасының ортасы дәл мекеменің орнына түседі. Телефон оны сурет қылып бір рет салады, сондықтан көлеңке емес, жиек қана.
 */
export const Tag = React.memo(function Tag({ title, kind, side, scheme, on }: { title: string; kind: StatusKind; side: Side; scheme: ColorScheme; on?: boolean }) {
  const size = on ? TAG_ON : TAG, { text, w } = tagOf(title, on), look = STATUS[scheme][kind];
  const ring = scheme === 'dark' ? '#0e1110' : '#ffffff', edge = on ? 2 : 1.5, line = on ? 0 : 1;
  const [bg, icon, fg] = on ? [SOLID[scheme][kind] ?? look.icon, ring, ring] : [look.bg, look.icon, look.fg];
  const lead = size.at - size.icon / 2 - edge - line;
  return (
    <View style={{ width: w, height: size.h, padding: edge, borderRadius: size.h / 2, backgroundColor: ring }}>
      <View style={{ flex: 1, flexDirection: side === 'left' ? 'row-reverse' : 'row', alignItems: 'center', gap: size.gap, borderRadius: size.h / 2, borderWidth: line, borderColor: `${look.icon}66`, backgroundColor: bg, ...(side === 'left' ? { paddingRight: lead } : { paddingLeft: lead }) }}>
        <Glyph name={STATUS_GLYPH[kind]} color={icon} size={size.icon} />
        <Text numberOfLines={1} allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: size.font, lineHeight: size.font + 5, color: fg }}>{text}</Text>
      </View>
    </View>
  );
});
