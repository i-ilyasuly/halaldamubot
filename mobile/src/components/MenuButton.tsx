import React from 'react';
import { Pressable } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { Icon } from './Icon';

export function MenuButton({ onPress }: { onPress?: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      style={{ width: 40, height: 40, borderRadius: 999, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}
    >
      <Icon name="menu" color={c.iconMenu} />
    </Pressable>
  );
}
