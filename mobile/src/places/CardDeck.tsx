import React, { useCallback, useEffect, useRef } from 'react';
import { Alert, FlatList, Pressable, Text, useWindowDimensions, View } from 'react-native';
import Animated, { useAnimatedScrollHandler, useSharedValue, withTiming } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { kindOf } from '../components/AnswerCard';
import { Status } from '../components/Status';
import { t } from '../i18n';
import { EASE } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { openRoute, sharePlace } from './actions';
import { rowAddress } from './address';
import { GisButton } from './GisButton';
import { PagerDots } from './PagerDots';
import { PlacePhoto } from './PlacePhoto';
import { OutlineButton } from './PlacesParts';
import type { PlaceDetail } from './store';

const SIDE = 16, GAP = 8, PEEK = 40; // PEEK — келесі карточканың шетінен көрініп тұратын бөлігі
const FIRST = 6; // алғаш салынатын карточкалар; қалғаны сырғытқан сайын
const BUTTON = 32;

const Card = React.memo(function Card({ p, w, onPress }: { p: PlaceDetail; w: number; onPress: (p: PlaceDetail) => void }) {
  const { c } = useTheme();
  const sub = p.dist ? [p.dist, rowAddress(p.address ?? '')].filter(Boolean).join(' · ') : p.address || p.subtitle;
  return (
    <Pressable onPress={() => onPress(p)} style={{ width: w, padding: 10, gap: 8, borderRadius: 18, backgroundColor: c.bgBase, boxShadow: SHADOW.lift }}>
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <PlacePhoto url={p.image} size={60} />
        <View style={{ flex: 1, gap: 2, justifyContent: 'center' }}>
          <Text numberOfLines={1} style={{ ...type.heading, lineHeight: 19, color: c.textPrimary }}>{p.title}</Text>
          <Text numberOfLines={1} style={{ ...type.label, lineHeight: 15, color: c.textSecondary }}>{sub}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 1 }}>
            <Status kind={kindOf(p.tone)} />
            <Text numberOfLines={1} style={{ flex: 1, ...type.micro, color: c.textSecondary }}>{p.until ?? ''}</Text>
          </View>
        </View>
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <GisButton height={BUTTON} onPress={async () => { if (!(await openRoute(p))) Alert.alert(t('place.routeFail')); }} />
        <OutlineButton height={BUTTON} label={t('place.shareBtn')} flex={1} onPress={async () => {
          const r = await sharePlace(p);
          if (r !== 'shared') Alert.alert(t(r === 'copied' ? 'place.copied' : 'place.shareFail'));
        }} />
      </View>
    </Pressable>
  );
});

/**
 * Картаның астындағы карточкалар: жақыннан алысқа, солға сырғытса — келесісі (Патша, 2026-12-28).
 * index сырттан өзгерсе (картадан белгі басылды, іздеу ауысты), карточкалар соған барады.
 */
export function CardDeck({ items, index, onIndex, onPress }: { items: PlaceDetail[]; index: number; onIndex: (i: number) => void; onPress: (p: PlaceDetail) => void }) {
  const { width: screen } = useWindowDimensions();
  const w = Math.min(screen - SIDE - GAP - PEEK, 340), step = w + GAP, count = items.length;
  const list = useRef<FlatList<PlaceDetail>>(null);
  const at = useSharedValue(index);
  const first = useSharedValue(Math.max(0, Math.min(index, count - 3)));
  const rest = useSharedValue(Math.max(0, Math.min(index, count - 3))); // first баратын мән
  const near = useSharedValue(index);
  const now = useRef(index);               // карточкалар тұрған орын
  const going = useRef<number | null>(null); // бағдарлама өзі апара жатқан орын: жолдағы карточкалар таңдалмайды
  const latest = useRef(onIndex);
  latest.current = onIndex;
  const passed = useCallback((i: number) => {
    if (going.current !== null) { if (i === going.current) going.current = null; return; }
    if (i !== now.current) { now.current = i; latest.current(i); }
  }, []);
  const grab = useCallback(() => { going.current = null; }, []);
  const onScroll = useAnimatedScrollHandler({
    onScroll: (e) => {
      const p = Math.max(0, Math.min(count - 1, e.contentOffset.x / step)), i = Math.round(p);
      at.set(p);
      if (i !== near.get()) { near.set(i); scheduleOnRN(passed, i); }
      const from = Math.max(0, Math.min(i, count - 3));
      // Карточка орнына тұрды: үш нүкте солға (не оңға) бір қадам жылжиды.
      if (Math.abs(p - i) < 0.02 && from !== rest.get()) {
        first.set(Math.abs(rest.get() - from) > 2 ? from : withTiming(from, { duration: 260, easing: EASE }));
        rest.set(from);
      }
    },
    onBeginDrag: () => { scheduleOnRN(grab); },
  }, [count, step]);
  useEffect(() => {
    if (index === now.current) return;
    const smooth = Math.abs(index - now.current) === 1;
    now.current = index; going.current = index;
    list.current?.scrollToOffset({ offset: index * step, animated: smooth });
  }, [index, items, step]);
  const row = useCallback(({ item }: { item: PlaceDetail }) => <Card p={item} w={w} onPress={onPress} />, [w, onPress]);
  return (
    <View pointerEvents="box-none">
      <Animated.FlatList ref={list} data={items} renderItem={row} keyExtractor={(p) => p.id} horizontal
        initialScrollIndex={index || undefined} getItemLayout={(_, i) => ({ length: step, offset: step * i, index: i })}
        initialNumToRender={FIRST} maxToRenderPerBatch={2} windowSize={5}
        snapToInterval={step} disableIntervalMomentum decelerationRate="fast" overScrollMode="never"
        showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" onScroll={onScroll} scrollEventThrottle={16}
        ItemSeparatorComponent={Space}
        contentContainerStyle={{ paddingTop: 8, paddingBottom: 12, paddingLeft: SIDE, paddingRight: screen - SIDE - w }} style={{ flexGrow: 0 }} />
      <PagerDots at={at} first={first} count={count} />
    </View>
  );
}
const Space = () => <View style={{ width: GAP }} />;
