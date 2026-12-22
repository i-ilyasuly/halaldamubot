import React from 'react';
import { Pressable, PressableProps, View } from 'react-native';
import { usePathname } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { useKeyboardVisible } from '../theme/useKeyboard';
import { REF } from '../theme/tokens';
import { Icon, IconName } from './Icon';
import { scanColors } from '../scanner/scanTheme';
import { permStore } from '../scanner/permStore';
import { dimStore } from '../menu/dimStore';

// Figma «Tab bar»: 64px биік, 3 таб 76×48 (r24), аралары 28, орталықта; белсенді таб — pill.
export function TabBarContainer({ children }: { children: React.ReactNode }) {
  const insets = useSafeAreaInsets();
  const kb = useKeyboardVisible();
  const { scheme, c } = useTheme();
  const path = usePathname();
  const denied = React.useSyncExternalStore(permStore.subscribe, permStore.get);
  const dim = React.useSyncExternalStore(dimStore.subscribe, dimStore.get);
  if (kb) return null;
  if (path.includes('scanner') && !denied) {
    // Сканер: камера толық экран, таб-бар — үстінде қалқып тұратын 264×64 «таблетка» (Figma: төменнен 20px).
    return (
      <View pointerEvents="box-none" style={{ position: 'absolute', left: 0, right: 0, bottom: Math.max(insets.bottom, 20), alignItems: 'center' }}>
        <View style={{ width: 228, height: 50, borderRadius: 25, backgroundColor: scanColors[scheme].floatBg, boxShadow: `0px 4px 14px ${scanColors[scheme].floatShadow}`, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
          {children}
        </View>
      </View>
    );
  }
  const places = path.includes('places');
  return (
    <View style={{ paddingBottom: Math.max(insets.bottom, REF.bottomReserve), ...(places ? { paddingTop: 8, backgroundColor: c.bgBase } : {}), ...(path.includes('scanner') && denied ? { backgroundColor: scheme === 'dark' ? '#000000' : '#111111' } : {}) }}>
      <View style={{ height: REF.tabBarHeight, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 36 }}>
        {children}
      </View>
      {dim ? <View pointerEvents="none" style={{ position: 'absolute', inset: 0, backgroundColor: c.bgOverlay, opacity: 0.5 }} /> : null}
    </View>
  );
}

type Props = PressableProps & { icon: IconName; isFocused?: boolean; label: string; ref?: React.Ref<any>; onReselect?: () => void };

export function TabButton({ icon, isFocused, label, ref, onReselect, onPress, ...rest }: Props) {
  const { c } = useTheme();
  return (
    <Pressable
      ref={ref}
      {...rest}
      // Белсенді табты қайта басу (чат ⇄ тарих): навигация орнына өз әрекетіміз.
      onPress={(e) => { if (isFocused && onReselect) { e.preventDefault?.(); onReselect(); } else onPress?.(e); }}
      accessibilityRole="tab"
      accessibilityLabel={label}
      accessibilityState={{ selected: !!isFocused }}
      style={{ width: 60, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: isFocused ? c.tabActiveBg : 'transparent' }}
    >
      <Icon name={icon} color={isFocused ? c.tabIconActive : c.tabIcon} size={21} />
    </Pressable>
  );
}
