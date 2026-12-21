import React from 'react';
import { Pressable, Text } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';

// Figma «Chip / State=off»: pill, 1px border/strong, pad 14, min-height 36, Inter SemiBold 13/18.
export function Chip({ label, onPress }: { label: string; onPress?: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      style={{
        minHeight: 36, paddingHorizontal: 15, borderRadius: 999, borderWidth: 1,
        borderColor: c.borderStrong, backgroundColor: c.bgBase,
        alignItems: 'center', justifyContent: 'center', flexDirection: 'row',
      }}
    >
      <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: c.textPrimary }}>{label}</Text>
    </Pressable>
  );
}
