import React from 'react';
import { View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { GlyphName, ROW_GLYPH, RowIcon } from '../theme/glyphs';
import { TILE_ALPHA, TileTint, TINTS } from '../theme/tiles';
import { Glyph } from './Glyph';

/** Түсті белгі: жұмсақ боялған төртбұрыш пен сол түстегі иконка. */
export function Tile({ glyph, tint, size = 32, icon = 21 }: { glyph: GlyphName; tint: TileTint; size?: number; icon?: number }) {
  const { c, scheme } = useTheme();
  const color = tint === 'accent' ? c.brandPrimary : TINTS[scheme][tint];
  return (
    <View style={{ width: size, height: size, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: color + TILE_ALPHA[scheme] }}>
      <Glyph name={glyph} color={color} size={icon} />
    </View>
  );
}

export const RowTile = ({ icon, tint, size }: { icon: RowIcon; tint: TileTint; size?: number }) => <Tile glyph={ROW_GLYPH[icon]} tint={tint} size={size} />;
