import React from 'react';
import { Text, View } from 'react-native';
import { t } from '../i18n';
import { useTheme } from '../theme/useTheme';
import { STATUS_GLYPH, StatusKind } from '../theme/glyphs';
import { STATUS } from '../theme/status';
import { type } from '../theme/type';
import { Glyph } from './Glyph';

export type { StatusKind } from '../theme/glyphs';
/** Мәртебенің сөзі: «Белсенді», «Мерзімі өткен», «Тоқтатылған», … */
export const statusText = (k: StatusKind) => t(`status.${k}`);

/** Мәртебе белгісі: түсі мен иконкасы ҚМДБ халалдаму сайтындағыдай (Патша, 2026-12-28). big — карточкада. */
export function Status({ kind, text, big }: { kind: StatusKind; text?: string; big?: boolean }) {
  const { scheme } = useTheme();
  const { bg, icon, fg } = STATUS[scheme][kind];
  return (
    <View style={{ alignSelf: 'flex-start', maxWidth: '100%', flexDirection: 'row', alignItems: 'center', gap: big ? 5 : 4, paddingVertical: big ? 4 : 3, paddingLeft: big ? 8 : 6, paddingRight: big ? 10 : 8, borderRadius: big ? 8 : 6, backgroundColor: bg }}>
      <Glyph name={STATUS_GLYPH[kind]} color={icon} size={big ? 20 : 15} />
      <Text numberOfLines={1} style={{ ...(big ? type.heading : type.labelStrong), color: fg, flexShrink: 1 }}>{text ?? statusText(kind)}</Text>
    </View>
  );
}
