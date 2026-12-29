import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { Status, StatusKind } from '../components/Status';
import { font } from '../theme/fonts';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { kindOf } from '../components/AnswerCard';
import { rowAddress } from './address';
import { PlaceHead } from './PlaceHead';
import type { PlaceDetail } from './store';

/** place — мекеме (суреті мен мерзімі бар биік карточка); болмаса, қоспа: аты, түсіндірмесі, мәртебесі. */
export type ListItem = { title: string; sub: string; kind: StatusKind; place?: { image?: string; until?: string } };

/** Мекеменің карточкадағы екінші жолы: қашықтығы, сосын көшесі. */
export const placeSub = (p: PlaceDetail) => (p.dist ? [p.dist, rowAddress(p.address ?? '')].filter(Boolean).join(' · ') : p.address || p.subtitle);
export const placeItem = (p: PlaceDetail): ListItem => ({ title: p.title, sub: placeSub(p), kind: kindOf(p.tone), place: { image: p.image, until: p.until } });

/** Мекемелер тізімінің карточкасы: чатта да, карта бетінің тізімінде де осы, сондықтан дизайны қашан да бірдей (Патша, 2026-12-29).
 *  Нөмірі карточканың сыртында, сол жағында, ортасында, фонсыз (Патша, 2026-12-28). */
export function ListCard({ n, item, onPress }: { n: number; item: ListItem; onPress?: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={`${n}. ${item.title}`} style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      {({ pressed }) => (
        <>
          <Text allowFontScaling={false} style={{ minWidth: 16, textAlign: 'center', fontFamily: font.semibold, fontSize: 15, lineHeight: 20, color: c.textSecondary }}>{n}</Text>
          <View style={{ flex: 1, padding: 10, borderRadius: 18, backgroundColor: pressed ? c.bgSurface2 : c.bgSurface }}>
            {item.place ? <PlaceHead title={item.title} sub={item.sub} kind={item.kind} {...item.place} /> : (
              <View style={{ minHeight: 38, flexDirection: 'row', alignItems: 'center', gap: 10, paddingLeft: 4 }}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text numberOfLines={1} style={{ ...type.heading, lineHeight: 19, color: c.textPrimary }}>{item.title}</Text>
                  {item.sub ? <Text numberOfLines={1} style={{ ...type.label, color: c.textSecondary }}>{item.sub}</Text> : null}
                </View>
                <View><Status kind={item.kind} /></View>
              </View>
            )}
          </View>
        </>
      )}
    </Pressable>
  );
}
