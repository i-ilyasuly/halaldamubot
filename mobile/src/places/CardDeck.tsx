import React, { useCallback, useEffect, useRef } from 'react';
import { Alert, FlatList, Pressable, Text, useWindowDimensions, View } from 'react-native';
import Animated, { useAnimatedScrollHandler, useSharedValue, withTiming } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { kindOf } from '../components/AnswerCard';
import { Icon } from '../components/Icon';
import { t } from '../i18n';
import { font } from '../theme/fonts';
import { dimmed, EASE } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { STATUS } from '../theme/status';
import { useTheme } from '../theme/useTheme';
import { openRoute, sharePlace } from './actions';
import { GisButton } from './GisButton';
import { tap } from './haptics';
import { placeSub } from './ListCard';
import { PagerDots } from './PagerDots';
import { PlaceHead } from './PlaceHead';
import { OutlineButton } from './PlacesParts';
import type { PlaceDetail } from './store';

const SIDE = 16, GAP = 8, PEEK = 40; // PEEK — келесі карточканың шетінен көрініп тұратын бөлігі
const FIRST = 6; // алғаш салынатын карточкалар; қалғаны сырғытқан сайын
const BUTTON = 32;

const Card = React.memo(function Card({
  p, w, saved, nearestActive, onPress, onToggleSave, onRouteMenu, onPickActive,
}: {
  p: PlaceDetail; w: number; saved: boolean; nearestActive?: PlaceDetail;
  onPress: (p: PlaceDetail) => void;
  onToggleSave?: (p: PlaceDetail) => void;
  onRouteMenu?: (p: PlaceDetail) => void;
  onPickActive?: (p: PlaceDetail) => void;
}) {
  const { c, scheme } = useTheme();
  const green = STATUS[scheme].active;
  const inactive = p.tone === 'expired' || p.tone === 'haram';
  return (
    <Pressable onPress={() => onPress(p)} style={{ width: w, padding: 10, gap: 8, borderRadius: 18, backgroundColor: c.bgBase, boxShadow: SHADOW.lift }}>
      <PlaceHead
        title={p.title}
        sub={placeSub(p)}
        kind={kindOf(p.tone)}
        until={p.until}
        image={p.image}
        right={onToggleSave ? (
          <Pressable
            onPress={(e) => { e.stopPropagation?.(); tap(10); onToggleSave(p); }}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={t(saved ? 'map.saved' : 'map.save')}
            style={({ pressed }) => ({ width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center', backgroundColor: saved ? green.bg : 'transparent', opacity: dimmed(pressed) })}
          >
            <Icon name="bookmark" color={saved ? green.fg : c.textTertiary} size={18} />
          </Pressable>
        ) : undefined}
      />
      {inactive && nearestActive && onPickActive ? (
        <Pressable
          onPress={(e) => { e.stopPropagation?.(); tap(12); onPickActive(nearestActive); }}
          accessibilityRole="button"
          style={({ pressed }) => ({
            height: 30, paddingHorizontal: 10, borderRadius: 999, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6,
            backgroundColor: green.bg, opacity: dimmed(pressed),
          })}
        >
          <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.medium, fontSize: 12, lineHeight: 16, color: green.fg }}>
            {t('map.nearestActive', { t: nearestActive.dist ? `${nearestActive.title} · ${nearestActive.dist}` : nearestActive.title })}
          </Text>
          <Icon name="chevR" color={green.fg} size={14} />
        </Pressable>
      ) : null}
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <GisButton
          height={BUTTON}
          onPress={async () => { tap(10); if (!(await openRoute(p))) Alert.alert(t('place.routeFail')); }}
          onLongPress={onRouteMenu ? () => { tap(16); onRouteMenu(p); } : undefined}
        />
        <OutlineButton height={BUTTON} label={t('place.shareBtn')} flex={1} onPress={async () => {
          tap(10);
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
export function CardDeck({
  items, index, savedIds, nearestActive, onIndex, onPress, onToggleSave, onRouteMenu, onPickActive,
}: {
  items: PlaceDetail[];
  index: number;
  savedIds?: ReadonlySet<string>;
  nearestActive?: PlaceDetail;
  onIndex: (i: number) => void;
  onPress: (p: PlaceDetail) => void;
  onToggleSave?: (p: PlaceDetail) => void;
  onRouteMenu?: (p: PlaceDetail) => void;
  onPickActive?: (p: PlaceDetail) => void;
}) {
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
    if (i !== now.current) { now.current = i; tap(8); latest.current(i); }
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
  const row = useCallback(({ item }: { item: PlaceDetail }) => (
    <Card
      p={item}
      w={w}
      saved={!!savedIds?.has(item.id)}
      nearestActive={nearestActive}
      onPress={onPress}
      onToggleSave={onToggleSave}
      onRouteMenu={onRouteMenu}
      onPickActive={onPickActive}
    />
  ), [w, savedIds, nearestActive, onPress, onToggleSave, onRouteMenu, onPickActive]);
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
