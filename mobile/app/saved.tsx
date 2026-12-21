import React from 'react';
import { View } from 'react-native';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';
import { MenuButton } from '../src/components/MenuButton';
import { SavedSkeleton } from '../src/states/StateParts';

// «Сақталғандар» — әзірге тек жүктелу (skeleton) күйі; нақты тізім кейінгі кезеңде.
export default function Saved() {
  const { c } = useTheme();
  const top = useTopInset();
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ position: 'absolute', left: 20, top: top + 8 }}><MenuButton /></View>
      <View style={{ position: 'absolute', left: 16, right: 16, top: top + (130 - 48) }}><SavedSkeleton /></View>
    </View>
  );
}
