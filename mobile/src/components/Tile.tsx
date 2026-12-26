import React from 'react';
import { View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { useTheme } from '../theme/useTheme';
import { ROW_PATHS, RowIcon, TILE_ALPHA, Tint, TINTS } from '../theme/tiles';

/** Түсті белгі: жұмсақ боялған төртбұрыш пен сол түстегі иконка. */
export function Tile({ paths, tint, size = 32, icon = 20 }: { paths: readonly string[]; tint: Tint; size?: number; icon?: number }) {
  const { scheme } = useTheme();
  const color = TINTS[scheme][tint];
  return (
    <View style={{ width: size, height: size, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: color + TILE_ALPHA[scheme] }}>
      <Svg width={icon} height={icon} viewBox="0 0 24 24" fill="none">
        {paths.map((d) => <Path key={d} d={d} stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />)}
      </Svg>
    </View>
  );
}

export const RowTile = ({ icon, tint, size }: { icon: RowIcon; tint: Tint; size?: number }) => <Tile paths={ROW_PATHS[icon]} tint={tint} size={size} />;
