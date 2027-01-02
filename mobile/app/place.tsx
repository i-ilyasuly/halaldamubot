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
import { statusText } from '../src/components/Status';
import { ask, knownLocation } from '../src/chat/send';
import { chatStore } from '../src/chat/store';
import { getLang, t } from '../src/i18n';
import { openRoute, RouteApp, sharePlace } from '../src/places/actions';
import { metres } from '../src/places/address';
import { tap } from '../src/places/haptics';
import {
  cleanBrandTitle,
  demoOrgDetail,
  mergeSeedAndDetail,
  orgStatusKind,
  orgSubtitle,
  OrgTab,
  ProductBucket,
  seedToDetail,
} from '../src/places/detail/model';
import {
  COLLAPSE_AT,
  OrgBottomDock,
  OrgCertStrip,
  OrgCityPicker,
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
  const params = useLocalSearchParams<{ id?: string; demo?: string; city?: string }>();
  const demo = useMemo<'bahandi' | 'rokos' | null>(() => {
    if (params.demo === 'bahandi' || params.demo === 'rokos') return params.demo;
    return getWebDemo();
  }, [params.demo]);

  const seed = useMemo(() => (demo ? null : placePageStore.seed()), [demo]);
  const targetId = demo ? demo : (typeof params.id === 'string' && params.id ? params.id : seed?.id ?? '');
  const reqCity = typeof params.city === 'string' ? params.city.trim() : '';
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
  const [citySheet, setCitySheet] = useState(false);
  const [selectedCity, setSelectedCity] = useState<string>('');
  const cityInitRef = useRef<string>('');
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
      .fetch(targetId, lang, reqCity)
      .then((remote) => {
        if (!alive) return;
        setDetail(mergeSeedAndDetail(seed, remote));
        setLoading(false);
      })
      .catch(() => {
        if (alive) setLoading(false);
      });
    return () => { alive = false; };
  }, [demo, targetId, lang, seed, reqCity]);

  // 4 сатылы бастапқы қала таңдау: сілтемедегі ?city= -> backend default_city -> қолданушы қаласы -> Барлық қалалар
  useEffect(() => {
    const cities = detail?.cities ?? [];
    if (!detail || cities.length < 2) return;
    const initKey = `${detail.org_key || detail.id}|${reqCity}|${cities.length}`;
    if (cityInitRef.current === initKey) return;
    cityInitRef.current = initKey;
    const findMatch = (raw: string) => {
      const low = raw.trim().toLowerCase();
      if (!low) return '';
      const exact = cities.find((c) => c.name.toLowerCase() === low);
      if (exact) return exact.name;
      const pref = cities.find((c) => low.includes(c.name.toLowerCase().slice(0, 5)) || c.name.toLowerCase().includes(low.slice(0, 5)));
      return pref?.name || '';
    };
    const picked =
      findMatch(reqCity) ||
      findMatch(detail.default_city || '') ||
      findMatch(prefsStore.get().city || '') ||
      '';
    setSelectedCity(picked);
  }, [detail, reqCity]);

  // Таңдалған қалаға қарай динамикалық мәртебе, куәлік, филиалдар және бағыт нүктесі
  const viewDetail = useMemo<ApiOrgDetail | null>(() => {
    if (!detail) return null;
    const cities = detail.cities ?? [];
    if (!selectedCity || cities.length < 2) return detail;
    const cInfo = cities.find((x) => x.name === selectedCity);
    if (!cInfo) return detail;
    const cityBranches = detail.branches.filter((b) => b.city === selectedCity);
    const nearest = (() => {
      if (!cityBranches.length) return null;
      if (!me) return cityBranches[0];
      return [...cityBranches].sort((a, b) => {
        const da = typeof a.lat === 'number' && typeof a.lon === 'number' ? metres(me, { lat: a.lat, lon: a.lon }) : Infinity;
        const db = typeof b.lat === 'number' && typeof b.lon === 'number' ? metres(me, { lat: b.lat, lon: b.lon }) : Infinity;
        return da - db;
      })[0];
    })();
    const cityCerts = detail.certificates.filter((x) => !x.city || x.city === selectedCity);
    return {
      ...detail,
      city: cInfo.name,
      status: cInfo.status,
      cert_number: cInfo.cert_number || detail.cert_number,
      cert_until: cInfo.cert_until || detail.cert_until,
      cert_url: cInfo.cert_url || detail.cert_url,
      certificates: cityCerts.length ? cityCerts : detail.certificates,
      branches: cityBranches.length ? cityBranches : detail.branches,
      address: nearest?.address || cInfo.name,
      lat: nearest?.lat ?? cInfo.lat ?? detail.lat,
      lon: nearest?.lon ?? cInfo.lon ?? detail.lon,
    };
  }, [detail, selectedCity, me]);

  const goBack = useCallback(() => {
    if (router.canGoBack()) router.back();
    else router.replace('/places');
  }, []);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (citySheet) { setCitySheet(false); return true; }
      if (pickedProduct) { setPickedProduct(null); return true; }
      if (routeTarget) { setRouteTarget(null); return true; }
      goBack();
      return true;
    });
    return () => sub.remove();
  }, [goBack, citySheet, pickedProduct, routeTarget]);

  const saved = useSaved();
  const saveKey = `place|${detail?.org_key || detail?.id || targetId}`;
  const isSaved = useMemo(() => saved.some((x) => x.key === saveKey), [saved, saveKey]);

  const toggleSave = useCallback(() => {
    if (!viewDetail) return;
    if (savedStore.get().some((x) => x.key === saveKey)) {
      savedStore.remove(saveKey);
    } else {
      const rt = toRouteTarget(viewDetail);
      savedStore.add({
        key: saveKey,
        group: 'place',
        title: viewDetail.title,
        sub: orgSubtitle(viewDetail),
        badge: rt.badge,
        tone: rt.tone,
        kind: kindOf(rt.tone),
      });
    }
  }, [viewDetail, saveKey]);

  const handleShare = useCallback(async () => {
    if (!viewDetail) return;
    const r = await sharePlace(toRouteTarget(viewDetail));
    if (r !== 'shared') Alert.alert(t(r === 'copied' ? 'place.copied' : 'place.shareFail'));
  }, [viewDetail]);

  const handleRoute = useCallback(
    async (branch?: ApiOrgBranch) => {
      if (!viewDetail) return;
      if (!(await openRoute(toRouteTarget(viewDetail, branch)))) Alert.alert(t('place.routeFail'));
    },
    [viewDetail],
  );

  const sendToChat = useCallback(
    (question: string) => {
      if (!viewDetail) return;
      const q = question.trim();
      if (!q) return;
      Keyboard.dismiss();
      setAskText('');
      const brand = cleanBrandTitle(viewDetail.title) || viewDetail.title;
      const lowQ = q.toLowerCase();
      const hasName = lowQ.includes(brand.toLowerCase()) || lowQ.includes(viewDetail.title.toLowerCase());
      const full = hasName ? q : `${brand}: ${q}`;
      chatStore.newChat();
      router.navigate('/chat');
      ask(full);
    },
    [viewDetail],
  );

  const routeOptions = useMemo(
    () => [
      { value: '2gis', label: t('place.route') },
      { value: 'yandex', label: t('map.routeYandex') },
      { value: 'google', label: t('map.routeGoogle') },
    ],
    [],
  );

  const cityOptions = useMemo(() => {
    const cities = detail?.cities ?? [];
    if (cities.length < 2) return [];
    return [
      {
        value: '',
        label: t('org.cityAll'),
        note: detail?.branches.length ? t('org.cityBranches', { n: detail.branches.length }) : undefined,
      },
      ...cities.map((ci) => {
        const stLabel = statusText(orgStatusKind(ci.status));
        const parts = [stLabel, ci.branch_count > 0 ? t('org.cityBranches', { n: ci.branch_count }) : ''].filter(Boolean);
        return { value: ci.name, label: ci.name, note: parts.join(' · ') };
      }),
    ];
  }, [detail]);

  if (!viewDetail || !detail) {
    return (
      <View style={{ flex: 1, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
        <AppLoader size="lg" color={c.brandPrimary} label={t('org.loading')} />
      </View>
    );
  }

  const subtitle = orgSubtitle(viewDetail);
  const bottomSafe = Math.max(insets.bottom, 12);
  const dockOffset = kb > 0 ? kb + 8 : bottomSafe;
  const orgCities = detail.cities ?? [];

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <OrgStickyHeader
        detail={viewDetail}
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
          detail={viewDetail}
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
          <OrgHeaderRow detail={viewDetail} subtitle={subtitle} />

          <OrgCityPicker
            city={selectedCity}
            cityCount={orgCities.length}
            branchCount={viewDetail.branches.length}
            onPress={() => setCitySheet(true)}
          />

          <OrgVisualTags
            tags={viewDetail.visual_tags}
            onPickTag={(tag) => {
              setTab('products');
              if (viewDetail.categories.includes(tag)) {
                setCategory(tag);
                setQuery('');
              } else {
                setCategory('all');
                setQuery(tag);
              }
            }}
          />

          <OrgCertStrip
            detail={viewDetail}
            onPress={() => setTab('passport')}
          />

          <View
            onLayout={(e) => { tabsY.current = e.nativeEvent.layout.y + 240; }}
            style={{ gap: 14, marginTop: 2 }}
          >
            <OrgTabs
              tab={tab}
              productsCount={viewDetail.counts.total || viewDetail.products.length}
              onChange={(next) => setTab(next)}
            />

            {tab === 'products' ? (
              <ProductsTab
                detail={viewDetail}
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
              <PassportTab detail={viewDetail} />
            ) : (
              <BranchesTab
                detail={viewDetail}
                me={me}
                onRouteBranch={(b) => handleRoute(b)}
                onRouteMenuBranch={(b) => setRouteTarget(toRouteTarget(viewDetail, b))}
              />
            )}
          </View>
        </View>
      </Animated.ScrollView>

      <OrgBottomDock
        scrolled={scrolled || kb > 0}
        suggestions={kb > 0 ? [] : viewDetail.suggestions}
        askValue={askText}
        onAskChange={setAskText}
        onAskSubmit={() => sendToChat(askText || viewDetail.suggestions[0] || '')}
        onSuggestionPress={(q) => sendToChat(q)}
        onRoute={() => handleRoute()}
        onRouteMenu={() => setRouteTarget(toRouteTarget(viewDetail))}
        onShare={handleShare}
        bottomOffset={dockOffset}
      />

      <ProductDetailModal
        product={pickedProduct}
        variant={pickedProduct?.org && pickedProduct.org !== viewDetail.org_key ? (pickedProduct.status === 'restaurant' ? 'place' : 'manufacturer') : viewDetail.variant}
        city={selectedCity || prefsStore.get().city || viewDetail.city || ''}
        onClose={() => setPickedProduct(null)}
        onZoomPhoto={(uri) => { setPickedProduct(null); setZoomUri(uri); }}
        onOpenOrg={
          pickedProduct?.org && pickedProduct.org !== viewDetail.org_key
            ? (orgKey, orgTitle) => {
                placePageStore.open({ id: orgKey, title: orgTitle, subtitle: '', cert: '', tone: 'halal', badge: '' });
                router.push({ pathname: '/place', params: { id: orgKey, ...(selectedCity ? { city: selectedCity } : {}) } });
              }
            : undefined
        }
        onSelectProduct={(p) => setPickedProduct(p)}
        onAskAi={(q) => sendToChat(q)}
      />

      <PhotoViewer uri={zoomUri} onClose={() => setZoomUri(null)} />

      <OptionSheet
        visible={citySheet}
        title={t('org.cityPick')}
        value={selectedCity}
        options={cityOptions}
        onPick={(nextCity) => {
          setCitySheet(false);
          setSelectedCity(nextCity);
        }}
        onClose={() => setCitySheet(false)}
      />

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
