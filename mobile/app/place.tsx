import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, BackHandler, Keyboard, Platform, View } from 'react-native';
import Animated, { useAnimatedScrollHandler, useSharedValue } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { router, useLocalSearchParams } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { ApiOrgBranch, ApiOrgDetail, ApiProduct } from '../src/api/client';
import { kindOf } from '../src/components/AnswerCard';
import { AppLoader } from '../src/components/AppLoader';
import { OptionSheet } from '../src/components/OptionSheet';
import { PhotoViewer } from '../src/components/PhotoViewer';
import { ask, knownLocation } from '../src/chat/send';
import { chatStore } from '../src/chat/store';
import { getLang, t } from '../src/i18n';
import { openRoute, RouteApp, sharePlace } from '../src/places/actions';
import { tap } from '../src/places/haptics';
import {
  cleanBrandTitle,
  demoOrgDetail,
  mergeSeedAndDetail,
  orgSubtitle,
  OrgTab,
  ProductBucket,
  seedToDetail,
} from '../src/places/detail/model';
import {
  COLLAPSE_AT,
  OrgBottomDock,
  OrgCertStrip,
  OrgHeaderRow,
  OrgHero,
  OrgStickyHeader,
  OrgTabs,
  OrgVisualTags,
} from '../src/places/detail/OrgParts';
import {
  BranchesTab,
  PassportTab,
  ProductDetailModal,
  ProductsTab,
} from '../src/places/detail/OrgTabsContent';
import { placePageStore } from '../src/places/placePageStore';
import type { PlaceDetail } from '../src/places/store';
import { prefsStore } from '../src/prefs';
import { savedStore, useSaved } from '../src/saved/savedStore';
import { useKeyboardHeight } from '../src/theme/useKeyboardHeight';
import { useTheme } from '../src/theme/useTheme';
import { useTopInset } from '../src/theme/useTopInset';

function getWebDemo(): 'bahandi' | 'rokos' | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const d = new URLSearchParams(window.location.search).get('demo');
  return d === 'bahandi' || d === 'rokos' ? d : null;
}

function toRouteTarget(d: ApiOrgDetail, branch?: ApiOrgBranch): PlaceDetail {
  const tone: PlaceDetail['tone'] =
    d.status === 'revoked' ? 'haram' : d.status === 'expired' ? 'expired' : d.status === 'soon' ? 'warn' : 'halal';
  return {
    id: branch?.id || d.id,
    title: d.title,
    subtitle: branch?.address || d.address,
    cert: d.cert_until ? t('place.cert', { d: d.cert_until }) : '',
    tone,
    badge: t(tone === 'haram' ? 'status.stopped' : tone === 'expired' ? 'status.expired' : tone === 'warn' ? 'status.soon' : 'card.halal'),
    lat: (branch ? branch.lat : d.lat) ?? undefined,
    lon: (branch ? branch.lon : d.lon) ?? undefined,
    address: branch?.address || d.address,
    category: d.category,
  };
}

/**
 * Мекеме беті: картадағы карточканы басқанда ашылады (Figma 04 · Карта).
 * Санатына қарай екі нұсқада көрсетіледі: тамақтану/орын (Халал) және өндіріс/өндіруші (Сертификатты + шошқа еті дабылы).
 */
export default function PlacePage() {
  const { c } = useTheme();
  const top = useTopInset();
  const insets = useSafeAreaInsets();
  const kb = useKeyboardHeight();
  const params = useLocalSearchParams<{ id?: string; demo?: string }>();
  const demo = useMemo<'bahandi' | 'rokos' | null>(() => {
    if (params.demo === 'bahandi' || params.demo === 'rokos') return params.demo;
    return getWebDemo();
  }, [params.demo]);

  const seed = useMemo(() => (demo ? null : placePageStore.seed()), [demo]);
  const targetId = demo ? demo : (typeof params.id === 'string' && params.id ? params.id : seed?.id ?? '');
  const lang: 'kz' | 'ru' = getLang() === 'ru' ? 'ru' : 'kz';

  const [detail, setDetail] = useState<ApiOrgDetail | null>(() => {
    if (demo) return demoOrgDetail(demo);
    if (targetId) {
      const cached = placePageStore.cached(targetId, lang);
      if (cached) return mergeSeedAndDetail(seed, cached);
    }
    return seed ? seedToDetail(seed) : null;
  });
  const [loading, setLoading] = useState(!demo && !placePageStore.cached(targetId, lang));
  const [tab, setTab] = useState<OrgTab>('products');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('all');
  const [bucket, setBucket] = useState<ProductBucket>('all');
  const [askText, setAskText] = useState('');
  const [scrolled, setScrolled] = useState(false);
  const [zoomUri, setZoomUri] = useState<string | null>(null);
  const [pickedProduct, setPickedProduct] = useState<(ApiProduct & { category?: string }) | null>(null);
  const [routeTarget, setRouteTarget] = useState<PlaceDetail | null>(null);
  const [me, setMe] = useState<{ lat: number; lon: number } | null>(null);

  const scrollRef = useRef<Animated.ScrollView>(null);
  const tabsY = useRef(460);
  const scrollY = useSharedValue(0);
  const collapsedSV = useSharedValue(false);

  const onScroll = useAnimatedScrollHandler({
    onScroll: (e) => {
      const y = e.contentOffset.y;
      scrollY.set(y);
      const isPast = y >= COLLAPSE_AT;
      if (isPast !== collapsedSV.value) {
        collapsedSV.value = isPast;
        scheduleOnRN(setScrolled, isPast);
      }
    },
  });

  useEffect(() => {
    knownLocation().then((loc) => { if (loc) setMe(loc); }).catch(() => {});
  }, []);

  useEffect(() => {
    if (demo || !targetId) {
      setLoading(false);
      return;
    }
    let alive = true;
    setLoading(!placePageStore.cached(targetId, lang));
    placePageStore
      .fetch(targetId, lang)
      .then((remote) => {
        if (!alive) return;
        setDetail(mergeSeedAndDetail(seed, remote));
        setLoading(false);
      })
      .catch(() => {
        if (alive) setLoading(false);
      });
    return () => { alive = false; };
  }, [demo, targetId, lang, seed]);

  const goBack = useCallback(() => {
    if (router.canGoBack()) router.back();
    else router.replace('/places');
  }, []);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (pickedProduct) { setPickedProduct(null); return true; }
      if (routeTarget) { setRouteTarget(null); return true; }
      goBack();
      return true;
    });
    return () => sub.remove();
  }, [goBack, pickedProduct, routeTarget]);

  const saved = useSaved();
  const saveKey = `place|${detail?.id ?? targetId}`;
  const isSaved = useMemo(() => saved.some((x) => x.key === saveKey), [saved, saveKey]);

  const toggleSave = useCallback(() => {
    if (!detail) return;
    if (savedStore.get().some((x) => x.key === saveKey)) {
      savedStore.remove(saveKey);
    } else {
      const rt = toRouteTarget(detail);
      savedStore.add({
        key: saveKey,
        group: 'place',
        title: detail.title,
        sub: orgSubtitle(detail),
        badge: rt.badge,
        tone: rt.tone,
        kind: kindOf(rt.tone),
      });
    }
  }, [detail, saveKey]);

  const handleShare = useCallback(async () => {
    if (!detail) return;
    const r = await sharePlace(toRouteTarget(detail));
    if (r !== 'shared') Alert.alert(t(r === 'copied' ? 'place.copied' : 'place.shareFail'));
  }, [detail]);

  const handleRoute = useCallback(
    async (branch?: ApiOrgBranch) => {
      if (!detail) return;
      if (!(await openRoute(toRouteTarget(detail, branch)))) Alert.alert(t('place.routeFail'));
    },
    [detail],
  );

  const sendToChat = useCallback(
    (question: string) => {
      if (!detail) return;
      const q = question.trim();
      if (!q) return;
      Keyboard.dismiss();
      setAskText('');
      const brand = cleanBrandTitle(detail.title) || detail.title;
      const lowQ = q.toLowerCase();
      const hasName = lowQ.includes(brand.toLowerCase()) || lowQ.includes(detail.title.toLowerCase());
      const full = hasName ? q : `${brand}: ${q}`;
      chatStore.newChat();
      router.navigate('/chat');
      ask(full);
    },
    [detail],
  );

  const routeOptions = useMemo(
    () => [
      { value: '2gis', label: t('place.route') },
      { value: 'yandex', label: t('map.routeYandex') },
      { value: 'google', label: t('map.routeGoogle') },
    ],
    [],
  );

  if (!detail) {
    return (
      <View style={{ flex: 1, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
        <AppLoader size="lg" color={c.brandPrimary} label={t('org.loading')} />
      </View>
    );
  }

  const subtitle = orgSubtitle(detail);
  const bottomSafe = Math.max(insets.bottom, 12);
  const dockOffset = kb > 0 ? kb + 8 : bottomSafe;

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <OrgStickyHeader
        detail={detail}
        topInset={top}
        scrollY={scrollY}
        scrolled={scrolled}
        onBack={goBack}
        onShare={handleShare}
      />

      <Animated.ScrollView
        ref={scrollRef}
        onScroll={onScroll}
        scrollEventThrottle={16}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ paddingBottom: bottomSafe + 132 }}
      >
        <OrgHero
          detail={detail}
          topInset={top}
          saved={isSaved}
          onBack={goBack}
          onToggleSave={toggleSave}
          onPhotoPress={(uri) => setZoomUri(uri)}
        />

        <View
          style={{
            marginTop: -24,
            borderTopLeftRadius: 24,
            borderTopRightRadius: 24,
            backgroundColor: c.bgBase,
            paddingHorizontal: 16,
            paddingTop: 18,
            gap: 14,
          }}
        >
          <OrgHeaderRow detail={detail} subtitle={subtitle} />

          <OrgVisualTags
            tags={detail.visual_tags}
            onPickTag={(tag) => {
              setTab('products');
              if (detail.categories.includes(tag)) {
                setCategory(tag);
                setQuery('');
              } else {
                setCategory('all');
                setQuery(tag);
              }
            }}
          />

          <OrgCertStrip
            detail={detail}
            onPress={() => setTab('passport')}
          />

          <View
            onLayout={(e) => { tabsY.current = e.nativeEvent.layout.y + 240; }}
            style={{ gap: 14, marginTop: 2 }}
          >
            <OrgTabs
              tab={tab}
              productsCount={detail.counts.total || detail.products.length}
              onChange={(next) => setTab(next)}
            />

            {tab === 'products' ? (
              <ProductsTab
                detail={detail}
                loading={loading}
                query={query}
                onQueryChange={setQuery}
                category={category}
                onCategoryChange={setCategory}
                bucket={bucket}
                onBucketChange={setBucket}
                onSelectProduct={setPickedProduct}
              />
            ) : tab === 'passport' ? (
              <PassportTab detail={detail} />
            ) : (
              <BranchesTab
                detail={detail}
                me={me}
                onRouteBranch={(b) => handleRoute(b)}
                onRouteMenuBranch={(b) => setRouteTarget(toRouteTarget(detail, b))}
              />
            )}
          </View>
        </View>
      </Animated.ScrollView>

      <OrgBottomDock
        scrolled={scrolled || kb > 0}
        suggestions={kb > 0 ? [] : detail.suggestions}
        askValue={askText}
        onAskChange={setAskText}
        onAskSubmit={() => sendToChat(askText || detail.suggestions[0] || '')}
        onSuggestionPress={(q) => sendToChat(q)}
        onRoute={() => handleRoute()}
        onRouteMenu={() => setRouteTarget(toRouteTarget(detail))}
        onShare={handleShare}
        bottomOffset={dockOffset}
      />

      <ProductDetailModal
        product={pickedProduct}
        variant={pickedProduct?.org && pickedProduct.org !== detail.org_key ? (pickedProduct.status === 'restaurant' ? 'place' : 'manufacturer') : detail.variant}
        city={prefsStore.get().city || detail.city || ''}
        onClose={() => setPickedProduct(null)}
        onZoomPhoto={(uri) => { setPickedProduct(null); setZoomUri(uri); }}
        onOpenOrg={
          pickedProduct?.org && pickedProduct.org !== detail.org_key
            ? (orgKey, orgTitle) => {
                placePageStore.open({ id: orgKey, title: orgTitle, subtitle: '', cert: '', tone: 'halal', badge: '' });
                router.push({ pathname: '/place', params: { id: orgKey } });
              }
            : undefined
        }
        onSelectProduct={(p) => setPickedProduct(p)}
        onAskAi={(q) => sendToChat(q)}
      />

      <PhotoViewer uri={zoomUri} onClose={() => setZoomUri(null)} />

      <OptionSheet
        visible={!!routeTarget}
        title={t('map.routePick')}
        options={routeOptions}
        onPick={async (app) => {
          const p = routeTarget;
          setRouteTarget(null);
          if (p && !(await openRoute(p, app as RouteApp))) Alert.alert(t('place.routeFail'));
        }}
        onClose={() => setRouteTarget(null)}
      />
    </View>
  );
}
