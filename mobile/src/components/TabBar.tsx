import React from 'react';
import { Pressable, PressableProps, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { useKeyboardVisible } from '../theme/useKeyboard';
import { REF } from '../theme/tokens';
import { Icon, IconName } from './Icon';

// Figma «Tab bar»: 64px биік, 3 таб 76×48 (r24), аралары 28, орталықта; белсенді таб — pill.
export function TabBarContainer({ children }: { children: React.ReactNode }) {
  const insets = useSafeAreaInsets();
  const kb = useKeyboardVisible();
  if (kb) return null;
  return (
    <View style={{ paddingBottom: Math.max(insets.bottom, REF.bottomReserve) }}>
      <View style={{ height: REF.tabBarHeight, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 28 }}>
        {children}
      </View>
    </View>
  );
}

type Props = PressableProps & { icon: IconName; isFocused?: boolean; label: string; ref?: React.Ref<any> };

export function TabButton({ icon, isFocused, label, ref, ...rest }: Props) {
  const { c } = useTheme();
  return (
    <Pressable
      ref={ref}
      {...rest}
      accessibilityRole="tab"
      accessibilityLabel={label}
      accessibilityState={{ selected: !!isFocused }}
      style={{ width: 76, height: 48, borderRadius: 24, alignItems: 'center', justifyContent: 'center', backgroundColor: isFocused ? c.tabActiveBg : 'transparent' }}
    >
      <Icon name={icon} color={isFocused ? c.tabIconActive : c.tabIcon} />
    </Pressable>
  );
}
