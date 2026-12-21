import React from 'react';
import { View } from 'react-native';
import { useTheme } from '../theme/useTheme';

// Келесі кезеңдерде (сканер, мекемелер) толтырылады.
export function PlaceholderScreen() {
  const { c } = useTheme();
  return <View style={{ flex: 1, backgroundColor: c.bgBase }} />;
}
