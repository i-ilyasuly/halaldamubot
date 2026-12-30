import React from 'react';
import { Text, View } from 'react-native';
import { Status, StatusKind } from '../components/Status';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { PlacePhoto } from './PlacePhoto';

/** Мекеменің суреті, аты, мекенжайы мен мәртебесі: картаның карточкасы да, чаттағы тізім де осыны көрсетеді. */
export function PlaceHead({ title, sub, kind, until, image, right }: { title: string; sub: string; kind: StatusKind; until?: string; image?: string; right?: React.ReactNode }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: 10 }}>
      <PlacePhoto url={image} size={60} />
      <View style={{ flex: 1, gap: 2, justifyContent: 'center' }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
          <Text numberOfLines={1} style={{ flex: 1, ...type.heading, lineHeight: 19, color: c.textPrimary }}>{title}</Text>
          {right}
        </View>
        <Text numberOfLines={1} style={{ ...type.label, lineHeight: 15, color: c.textSecondary }}>{sub}</Text>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 1 }}>
          <Status kind={kind} />
          <Text numberOfLines={1} style={{ flex: 1, ...type.micro, color: c.textSecondary }}>{until ?? ''}</Text>
        </View>
      </View>
    </View>
  );
}
