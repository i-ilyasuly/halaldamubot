import React from 'react';
import { View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { GlyphName, ROW_GLYPH, RowIcon } from '../theme/glyphs';
import { TILE_ALPHA, Tint, TINTS } from '../theme/tiles';
import { Glyph } from './Glyph';

/** Түсті белгі: жұмсақ боялған төртбұрыш пен сол түстегі иконка. */
export function Tile({ glyph, tint, size = 32, icon = 21 }: { glyph: GlyphName; tint: Tint; size?: number; icon?: number }) {
  const { scheme } = useTheme();
  const color = TINTS[scheme][tint];
  return (
    <View style={{ width: size, height: size, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: color + TILE_ALPHA[scheme] }}>
      <Glyph name={glyph} color={color} size={icon} />
    </View>
  );
}

export const RowTile = ({ icon, tint, size }: { icon: RowIcon; tint: Tint; size?: number }) => <Tile glyph={ROW_GLYPH[icon]} tint={tint} size={size} />;
