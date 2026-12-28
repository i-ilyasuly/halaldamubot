import React from 'react';
import Svg, { Path } from 'react-native-svg';
import { GlyphName, GLYPHS } from '../theme/glyphs';

/** Iconsax иконкасы. Bulk стилінде бір түстің екі реңі болады: ашығы — сол түстің мөлдір қабаты. */
export const Glyph = React.memo(function Glyph({ name, color, size }: { name: GlyphName; color: string; size: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      {GLYPHS[name].map(([d, opacity], i) => <Path key={i} d={d} fill={color} fillOpacity={opacity ?? 1} />)}
    </Svg>
  );
});
