import React, { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { Alert, BackHandler, FlatList, Keyboard, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import * as Location from 'expo-location';
import { useTabSpace } from '../../src/components/TabBar';
import { api, ApiItem, ApiPlace } from '../../src/api/client';
import { kindOf } from '../../src/components/AnswerCard';
import { AppLoader } from '../../src/components/AppLoader';
import { Icon } from '../../src/components/Icon';
import { OptionSheet } from '../../src/components/OptionSheet';
import { fmtDist, toPlaceDetail } from '../../src/places/mapPlaces';
import { currentLocation, knownLocation } from '../../src/chat/send';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardHeight } from '../../src/theme/useKeyboardHeight';
import { font } from '../../src/theme/fonts';
import { dimmed } from '../../src/theme/motion';
import { SHADOW } from '../../src/theme/shadow';
import { STATUS } from '../../src/theme/status';
import { REF } from '../../src/theme/tokens';
import { CategoryBar, CompassButton, MapPill, RoundButton, SearchBar, ZoomButtons } from '../../src/places/MapControls';
import { openRoute, RouteApp } from '../../src/places/actions';
import { Category, filterPlaces, isPlaceActive } from '../../src/places/filter';
import { tap } from '../../src/places/haptics';
import { MapCameraView, PlaceMap, PlaceMapHandle } from '../../src/places/PlaceMap';
import { CITIES, cityCenter } from '../../src/places/cities';
import { ALL_KZ, prefsStore, usePrefs } from '../../src/prefs';
import { metres } from '../../src/places/address';
import { CardDeck } from '../../src/places/CardDeck';
import { ListCard, placeItem } from '../../src/places/ListCard';
import { toPoints } from '../../src/places/points';
import { MAP_FULL, PrimaryButton } from '../../src/places/PlacesParts';
import { PlaceDetail, placesStore } from '../../src/places/store';
import { placePageStore } from '../../src/places/placePageStore';
import { shortName } from '../../src/places/tags';
import { savedStore, useSaved } from '../../src/saved/savedStore';
import { t } from '../../src/i18n';
import { type } from '../../src/theme/type';

const KAZAKHSTAN = { lat: 48.2, lon: 67.5, km: 3000 };
const DEMO: PlaceDetail = { id: '1', title: '«Улан» кафесі', subtitle: 'Кафе · Абай даңғ. 12 · 350 м · жаяу 5 мин', cert: 'Сертификат № 0451-KZ · 31.12.2027 дейін жарамды', tone: 'halal', badge: 'Халал' };

function isDemo(): boolean {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return false;
  return new URLSearchParams(window.location.search).get('demo') === 'places-3';
}

// Басқа қаладан табылған мекеме (сервер іздеуі): қашықтығы белгісіз, сондықтан көрсетілмейді.
function farPlace(it: ApiItem): PlaceDetail | null {
  if (it.kind !== 'company' || it.status === 'unknown') return null;
  const p: ApiPlace = { id: it.id, title: it.title, address: it.address, region: it.region, status: it.status, date_end: it.date_end, lat: it.lat, lon: it.lon, distance_m: null, image_url: it.image_url, category: (it as { category_type?: ApiPlace['category'] }).category_type };
  return { ...toPlaceDetail(p), dist: undefined, subtitle: [it.region, it.address].filter(Boolean).join(' · ') };
}

// Нақты GPS орнынан қашықтықты қайта есептеу («Жақыннан» сүзгісі қай қаланы қарап тұрса да пайдаланушының өз орнына жақынын бірінші қояды).
function withRealDist(p: PlaceDetail, loc: { lat: number; lon: number } | null): PlaceDetail {
  if (!loc || typeof p.lat !== 'number' || typeof p.lon !== 'number') return p;
  const m = metres(loc, { lat: p.lat, lon: p.lon });
  return { ...p, m, dist: fmtDist(m) };
}

// Толық экран карта: жоғарыда іздеу, санаттар мен сүзгілер, төменде таңдалған орын, екі шетінде тізім, компас, zoom және «менің орным».
export default function Places() {
  const { c, scheme } = useTheme();
  const top = useTopInset();
  const space = useTabSpace();
  const demo = useMemo(isDemo, []);
  const [list, setList] = useState<PlaceDetail[]>([]); // қала бойынша барлық мекеме, жақыннан алысқа
  const [homeList, setHomeList] = useState<PlaceDetail[]>([]); // пайдаланушының өз нақты GPS орны маңындағы мекемелер
  const homeLoading = React.useRef(false);
  const [me, setMe] = useState<{ lat: number; lon: number } | null>(null);
  const [status, setStatus] = useState<'idle' | 'loading' | 'denied' | 'nofix' | 'empty' | 'error'>('idle');
  const [pick, setPick] = useState<PlaceDetail | null>(() => placesStore.get()[placesStore.selected()] ?? null);
  // Камера баратын мекеме: картадан, тізімнен не чаттан басылғаны. Карточканы сырғыту камераны үлкейтпейді, тек көрінбей тұрғанына жылжытады.
  const [goal, setGoal] = useState<{ p: PlaceDetail; n: number } | null>(() => (pick ? { p: pick, n: 0 } : null));
  const mapRef = React.useRef<PlaceMapHandle | null>(null); // «+» мен «−» батырмаларын қайта рендерсіз, 60 FPS басқару
  const [north, setNorth] = useState(0); // компас басылғанда солтүстікке түзету
  const [mapView, setMapView] = useState<MapCameraView | null>(null);
  const [fetchedAt, setFetchedAt] = useState<{ lat: number; lon: number } | null>(null);
  const [reveal, setReveal] = useState<{ lat: number; lon: number; n: number } | undefined>();
  const target = React.useCallback((p: PlaceDetail | null) => { setPick(p); setGoal((v) => (p ? { p, n: (v?.n ?? 0) + 1 } : null)); }, []);
  const base = React.useRef<{ lat: number; lon: number } | null>(null); // тізімнің қашықтықтары осы жерден есептелген
  const loading = React.useRef(false);
  const [cam, setCam] = useState<{ lat: number; lon: number; delta: number; n: number; jump?: boolean } | null>(null); // пайдаланушы өзі сұраған көрініс
  const [start, setStart] = useState<{ lat: number; lon: number; delta: number } | null>(null); // карта салынатын жер: белгілі орын, болмаса қаласы
  const area = usePrefs().area; // профильде таңдалған қала; '' — телефонның орны бойынша
  const loaded = React.useRef<string | null>(null); // тізім қай қаланікі
  const [activeOnly, setActiveOnly] = useState(false); // «Тек белсенді» сүзгісі
  const [listByNear, setListByNear] = useState(false); // тізімде жақыннан сұрыптау
  const [citySheet, setCitySheet] = useState(false);
  const [routeFor, setRouteFor] = useState<PlaceDetail | null>(null);
  const [sameBuilding, setSameBuilding] = useState<PlaceDetail[]>([]);
  const saved = useSaved();
  const savedIds = useMemo(() => new Set(saved.filter((i) => i.group === 'place' && i.key.startsWith('place|')).map((i) => i.key.slice(6))), [saved]);
  const toggleSave = React.useCallback((p: PlaceDetail) => {
    const key = `place|${p.id}`;
    if (savedStore.get().some((x) => x.key === key)) savedStore.remove(key);
    else savedStore.add({ key, group: 'place', title: p.title, sub: p.address || p.subtitle, badge: p.badge, tone: p.tone, kind: kindOf(p.tone) });
  }, []);

  const locate = React.useCallback(async (mine = false) => {
    if (loading.current) return;
    loading.current = true;
    setStatus('loading');
    await prefsStore.ready();
    const want = prefsStore.get().area;
    try {
      const loc = await currentLocation(mine).catch(() => undefined);
      if (loc) {
        setMe(loc);
        if (mine) setCam((v) => ({ ...loc, delta: 0.012, n: (v?.n ?? 0) + 1 }));
      }
      // Қала таңдалса, соның ортасынан ізделеді: өз орны белгісіз болса да, мекемелері көрінеді.
      const from = want === ALL_KZ ? KAZAKHSTAN : want ? { ...cityCenter(want), km: 30 } : loc ? { ...loc, km: 30 } : null;
      if (!from) setStatus(loc === undefined ? 'nofix' : 'denied');
      else {
        // 30 км — қала түгел кіреді; қайсысы жақын екенін пайдаланушы картадан өзі көреді.
        const r = await api.places(from.lat, from.lon, from.km, 5000, undefined, undefined, true);
        const own = (p: ApiPlace): ApiPlace => (want && p.lat !== null && p.lon !== null ? { ...p, distance_m: loc ? metres(loc, { lat: p.lat, lon: p.lon }) : null } : p); // қашықтық қала ортасынан емес, өзінен
        base.current = loc ?? null;
        loaded.current = want;
        setFetchedAt(want === ALL_KZ ? null : { lat: from.lat, lon: from.lon });
        const mapped = [...r.items, ...(r.unplaced ?? [])].map((p) => toPlaceDetail(own(p)));
        setList(mapped);
        if (loc && !want) setHomeList(mapped);
        setStatus(r.items.length ? 'idle' : 'empty');
      }
    } catch { setStatus('error'); }
    loading.current = false;
    // Жүктеліп жатқанда қала тағы ауысса, соңғы таңдалғаны алынады.
    if (want !== prefsStore.get().area) locate();
  }, []);

  /** Пайдаланушы картаны басқа ауданға/қалаға жылжытқанда «Осы аймақтан іздеу» басылса. */
  const searchInView = React.useCallback(async () => {
    if (loading.current || !mapView) return;
    tap(12);
    loading.current = true;
    setStatus('loading');
    const centerAt = { lat: mapView.lat, lon: mapView.lon };
    try {
      const r = await api.places(centerAt.lat, centerAt.lon, 30, 5000, undefined, undefined, true);
      const loc = base.current ?? me;
      const own = (p: ApiPlace): ApiPlace => (p.lat !== null && p.lon !== null ? { ...p, distance_m: loc ? metres(loc, { lat: p.lat, lon: p.lon }) : p.distance_m } : p);
      setFetchedAt(centerAt);
      setSameBuilding([]);
      setList([...r.items, ...(r.unplaced ?? [])].map((p) => toPlaceDetail(own(p))));
      setStatus(r.items.length ? 'idle' : 'empty');
    } catch { setStatus('error'); }
    loading.current = false;
  }, [mapView, me]);

  // «Жақыннан» басылғанда пайдаланушының өз GPS орны маңындағы тізім әлі жүктелмесе (мыс. басқа қала таңдалғанда) — бірден жүктейді.
  useEffect(() => {
    if (!listByNear || demo || homeList.length || homeLoading.current) return;
    let gone = false;
    homeLoading.current = true;
    (async () => {
      const loc = me ?? base.current ?? (await knownLocation().catch(() => null)) ?? (await currentLocation(false).catch(() => null));
      if (!loc || gone) { homeLoading.current = false; return; }
      if (!me) setMe(loc);
      try {
        const r = await api.places(loc.lat, loc.lon, 30, 5000, undefined, undefined, true);
        if (!gone) {
          base.current = loc;
          setHomeList([...r.items, ...(r.unplaced ?? [])].map((p) => toPlaceDetail(p)));
        }
      } catch {}
      homeLoading.current = false;
    })();
    return () => { gone = true; };
  }, [listByNear, demo, homeList.length, me]);

  useEffect(() => {
    if (loaded.current !== null && loaded.current !== area) {
      setList([]); setPick(null); setGoal(null); setSameBuilding([]);
      if (area === ALL_KZ) setCam((v) => ({ lat: KAZAKHSTAN.lat, lon: KAZAKHSTAN.lon, delta: 16, n: (v?.n ?? 0) + 1 }));
      else if (area) setCam((v) => ({ ...cityCenter(area), delta: 0.12, n: (v?.n ?? 0) + 1 }));
      else if (me) setCam((v) => ({ ...me, delta: 0.03, n: (v?.n ?? 0) + 1 }));
      locate();
    }
  }, [area, locate]); // eslint-disable-line react-hooks/exhaustive-deps
  // Фонда алдын ала жүктеу: рұқсат бұрын берілген болса, бет ашылғанша орындар мен карта дайын тұрады.
  React.useEffect(() => {
    if (demo || Platform.OS === 'web') return;
    Location.getForegroundPermissionsAsync().then((p) => { if (p.status === 'granted') locate(); }).catch(() => {});
  }, [demo, locate]);
  useFocusEffect(React.useCallback(() => {
    if (!demo && !list.length) locate();
  }, [demo, list.length, locate]));
  const [sheetH, setSheetH] = useState(0);
  const [query, setQuery] = useState('');
  const [chip, setCategory] = useState<Category>('all');
  const category = useDeferredValue(chip); // батырма бірден боялады, тізім мен карта соңынан
  const [asList, setAsList] = useState(false);
  // Карта қай кезде ашылса да, пайдаланушының өз орны көрінеді (Патша, 2026-12-27). Чаттан ашылса, сол көрініс бір рет көрсетіледі.
  // Камера бет ашылған сәтте ғана жылжиды: фонда тұрған карта жылжу бұйрығын елемейтін, содан бөтен жерде қалып қоятын.
  const touched = React.useRef(false);
  const [guests, setGuests] = useState(() => !!placesStore.view()); // чаттан ашылса, сол жауаптың орындары да көрінеді; өзі ашқанда тек тізімнікі
  const goHome = React.useCallback((loc: { lat: number; lon: number }) => { setMe(loc); setCam((v) => ({ ...loc, delta: 0.03, jump: true, n: (v?.n ?? 0) + 1 })); }, []);
  useEffect(() => { knownLocation().then((loc) => setStart(loc ? { ...loc, delta: 0.03 } : { ...cityCenter(prefsStore.get().city), delta: 0.12 })); }, []);
  useFocusEffect(React.useCallback(() => {
    if (demo || placesStore.takeAsked()) return;
    let gone = false;
    touched.current = false;
    setGuests(false);
    setQuery(''); setCategory('all'); target(null); setAsList(false); setSameBuilding([]);
    (async () => {
      const known = await knownLocation();
      if (known && !gone) goHome(known);
      if ((await Location.getForegroundPermissionsAsync().catch(() => null))?.status !== 'granted') return;
      const now = await currentLocation().catch(() => null);
      // Пайдаланушы картаны өзі жылжытып үлгерсе, камера оның қолынан тартып алынбайды.
      if (now && !gone && !touched.current && (!known || metres(known, now) > 60)) goHome(now);
      // Басқа жерге барып алған болса, «ең жақыны» жаңа орнынан қайта есептеледі.
      if (now && !gone && base.current && metres(base.current, now) > 300) locate();
    })();
    return () => { gone = true; };
  }, [demo, goHome, locate, target]));
  // Чатта басылған орын картада таңдалып көрсетіледі; «Бәрін» басылса, сол радиус пен сол мекеме түгел көрінеді.
  const showView = () => {
    const v = placesStore.view();
    setCam((was) => (v?.at ? { ...v.at, jump: true, n: (was?.n ?? 0) + 1 } : null));
    setQuery(v?.query ?? ''); setCategory(v?.category ?? 'all'); setSameBuilding([]);
  };
  useEffect(() => { if (placesStore.view()) showView(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => placesStore.subscribe(() => { if (!placesStore.view()) return; setGuests(true); showView(); setAsList(false); target(placesStore.get()[placesStore.selected()] ?? null); }), []); // eslint-disable-line react-hooks/exhaustive-deps
  const all = useMemo(() => {
    if (!guests) return list;
    const have = new Set(list.map((p) => p.id));
    return [...list, ...placesStore.get().filter((p) => !have.has(p.id))];
  }, [list, pick, guests]);
  const [far, setFar] = useState<PlaceDetail[]>([]); // осы маңнан табылмаса, бүкіл Қазақстаннан
  const near = useMemo(() => filterPlaces(all, category, query, activeOnly), [all, category, query, activeOnly]);
  useEffect(() => {
    setFar([]);
    const q = query.trim();
    if (q.length < 3 || near.length) return;
    let gone = false;
    const timer = setTimeout(() => {
      api.search(q).then((r) => { if (!gone) setFar(filterPlaces(r.items.map(farPlace).filter((p): p is PlaceDetail => !!p), category, '', activeOnly)); }).catch(() => {});
    }, 450);
    return () => { gone = true; clearTimeout(timer); };
  }, [query, category, activeOnly, near.length]);
  const shown = near.length ? near : far;
  const choose = React.useCallback((p: PlaceDetail) => {
    Keyboard.dismiss();
    if (!list.some((x) => x.id === p.id) && homeList.some((x) => x.id === p.id)) {
      setList(homeList);
      const loc = me ?? base.current;
      if (loc) setFetchedAt(loc);
    }
    setCam(null);
    target(p);
    setAsList(false);
  }, [homeList, list, me, target]);
  const back = React.useCallback(() => {
    Keyboard.dismiss();
    if (citySheet) { setCitySheet(false); return true; }
    if (routeFor) { setRouteFor(null); return true; }
    if (sameBuilding.length) { setSameBuilding([]); return true; }
    if (asList) { setAsList(false); return true; }
    if (query) { setQuery(''); return true; }
    return false;
  }, [asList, query, citySheet, routeFor, sameBuilding.length]);
  useFocusEffect(React.useCallback(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', back);
    return () => sub.remove();
  }, [back]));

  // Карточкалар нағыз қашықтықпен: ең жақыны бірінші (Патша, 2026-12-28).
  // Тізімде «Жақыннан» басылса, басқа қаланы қарап тұрса да пайдаланушының өз нақты орнына (homeList) ең жақыны бірінші тұрады.
  const cards = useMemo(() => (demo ? [DEMO] : [...shown].sort((a, b) => (a.m ?? Infinity) - (b.m ?? Infinity) || 0)), [demo, shown]);
  const listData = useMemo(() => {
    if (!listByNear) return shown;
    const realLoc = me ?? base.current;
    const seen = new Set<string>();
    const pool: PlaceDetail[] = [];
    for (const p of [...homeList, ...all]) {
      if (seen.has(p.id)) continue;
      seen.add(p.id);
      pool.push(withRealDist(p, realLoc));
    }
    const filtered = filterPlaces(pool, category, query, activeOnly);
    const source = filtered.length ? filtered : far.map((p) => withRealDist(p, realLoc));
    return [...source].sort((a, b) => (a.m ?? Infinity) - (b.m ?? Infinity) || 0);
  }, [listByNear, shown, me, homeList, all, category, query, activeOnly, far]);
  const idx = Math.max(0, pick ? cards.findIndex((p) => p.id === pick.id) : 0);
  const sel = cards[idx];
  const swiped = (i: number) => {
    const p = cards[i];
    if (!p) return;
    setPick(p);
    if (sameBuilding.length && !sameBuilding.some((x) => x.id === p.id)) setSameBuilding([]);
    if (typeof p.lat === 'number') setReveal((v) => ({ lat: p.lat as number, lon: p.lon as number, n: (v?.n ?? 0) + 1 }));
  };

  // Картадағы белгі басылғанда: сол ғимаратта (35 м ішінде) 2+ мекеме тұрса, бәрін көрсетіп береді (ТРЦ ішіндегі орындар).
  const selectPin = React.useCallback((id: string) => {
    const p = shown.find((x) => x.id === id) ?? null;
    setCam(null);
    target(p);
    if (p && typeof p.lat === 'number' && typeof p.lon === 'number') {
      const at = { lat: p.lat, lon: p.lon };
      const group = shown.filter((x) => typeof x.lat === 'number' && typeof x.lon === 'number' && metres(at, { lat: x.lat, lon: x.lon }) <= 35);
      if (group.length >= 2) {
        group.sort((a, b) => Number(isPlaceActive(b)) - Number(isPlaceActive(a)) || a.title.localeCompare(b.title));
        setSameBuilding(group);
      } else setSameBuilding([]);
    } else setSameBuilding([]);
  }, [shown, target]);

  // Нүктесі белгісіз мекеме картада белгісіз қалады, бірақ тізімде мекенжайымен тұрады.
  // Белгілер бір-ақ рет қойылады; санат пен іздеу тек қайсысы көрінетінін айтады.
  const points = useMemo(() => toPoints([...all, ...far].filter((p) => typeof p.lat === 'number' && typeof p.lon === 'number')), [all, far]);
  const only = useMemo(() => (shown.length === all.length ? undefined : new Set(shown.map((p) => p.id))), [shown, all]);
  const spec = demo ? MAP_FULL : { ...MAP_FULL, pins: MAP_FULL.pins.slice(0, Math.min(Math.max(shown.length, 1), MAP_FULL.pins.length)).map((p, i) => ({ ...p, selected: i === idx })) };
  // Іздеу не санат таңдалғанын көрсетпесе, карта сол тізімнің біріншісіне барады.
  const aim = goal && shown.some((p) => p.id === goal.p.id) ? goal.p : (query || far.length) && shown[0] ? shown[0] : null;
  const center = cam ?? (aim && typeof aim.lat === 'number' ? { lat: aim.lat, lon: aim.lon as number, delta: 0.012, n: aim === goal?.p ? goal.n : 0, near: aim === goal?.p } : me ? { ...me, delta: 0.05 } : start ?? undefined);
  const [boxH, setBoxH] = useState<number>(REF.height);
  const [headH, setHeadH] = useState(112);
  const kb = useKeyboardHeight();
  const head = top + 8;
  const city = usePrefs().city;
  const cityLabel = area === ALL_KZ ? t('map.allKzShort') : area || city || '';
  const searchBadge = cityLabel || undefined;
  const showSearchArea = !asList && !demo && area !== ALL_KZ && status !== 'loading' && !!mapView && !!fetchedAt && mapView.zoom >= 8 && metres(fetchedAt, mapView) > 8000;
  const rotated = !asList && Math.abs(mapView?.heading ?? 0) > 5;
  const cityOptions = useMemo(() => [
    { value: '', label: t('prof.cityAuto') },
    ...CITIES.map((name) => ({ value: name, label: name })),
    { value: ALL_KZ, label: t('prof.cityAll'), note: t('prof.cityAllNote') },
  ], []);
  const routeOptions = useMemo(() => [
    { value: '2gis', label: t('place.route') },
    { value: 'yandex', label: t('map.routeYandex') },
    { value: 'google', label: t('map.routeGoogle') },
  ], []);

  return (
    <View style={{ flex: 1, backgroundColor: c.bgSurface2 }}>
      <View style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0, overflow: 'hidden' }} onLayout={(e) => setBoxH(e.nativeEvent.layout.height)}>
        {start || demo ? (
          <PlaceMap
            spec={spec}
            points={demo ? [] : points}
            only={only}
            me={me ?? undefined}
            selected={sel?.id}
            focus={center}
            reveal={reveal}
            mapRef={mapRef}
            north={north}
            onTouch={() => { touched.current = true; }}
            onViewChange={setMapView}
            onClusterFocus={(at) => { touched.current = true; setCam((v) => ({ ...at, n: (v?.n ?? 0) + 1 })); }}
            onSelect={selectPin}
            topPadding={head + headH}
            bottomPadding={sheetH}
            width="100%"
            height={boxH}
          />
        ) : null}
      </View>
      {asList ? (
        <View style={{ position: 'absolute', inset: 0, backgroundColor: c.bgBase }}>
          <FlatList data={listData} keyExtractor={(p) => p.id} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false} initialNumToRender={12}
            contentContainerStyle={{ paddingTop: head + headH + 6, paddingHorizontal: 16, paddingBottom: Math.max(kb, space) + 72, gap: 8 }}
            onScrollBeginDrag={() => Keyboard.dismiss()}
            ListHeaderComponent={!near.length && far.length ? <Text style={{ ...type.labelStrong, color: c.textSecondary, paddingVertical: 4 }}>{t('map.far')}</Text> : undefined}
            ListEmptyComponent={
              status === 'loading'
                ? <View style={{ paddingTop: 48, alignItems: 'center' }}><AppLoader size="lg" color={c.brandPrimary} label={t('map.loading')} /></View>
                : <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t(all.length || query ? 'map.nothing' : status === 'denied' ? 'map.need' : status === 'nofix' ? 'map.nofix' : 'map.nothing')}</Text>
            }
            renderItem={({ item, index }) => <ListCard n={index + 1} item={placeItem(item)} onPress={() => { tap(10); choose(item); }} />} />
        </View>
      ) : null}
      <View pointerEvents="box-none" onLayout={(e) => setHeadH(e.nativeEvent.layout.height)} style={{ position: 'absolute', left: 0, right: 0, top: head, gap: 8 }}>
        <SearchBar value={query} badge={searchBadge} onBadgePress={() => { tap(10); Keyboard.dismiss(); setCitySheet(true); }} onChange={(v) => { setCam(null); setSameBuilding([]); setQuery(v); }} onFocus={() => setAsList(true)} />
        <CategoryBar
          value={chip}
          onChange={(v) => { tap(10); setCam(null); setSameBuilding([]); setCategory(v); }}
          activeOnly={activeOnly}
          onToggleActive={() => { tap(10); setSameBuilding([]); setActiveOnly((v) => !v); }}
        />
        {asList || showSearchArea ? (
          <View pointerEvents="box-none" style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 16 }}>
            {asList ? (
              <MapPill label={t(listByNear ? 'map.sortNear' : 'map.sortDefault')} active={listByNear} onPress={() => { tap(10); setListByNear((v) => !v); }} />
            ) : (
              <MapPill label={t('map.searchArea')} icon="search18" onPress={searchInView} />
            )}
          </View>
        ) : null}
      </View>
      {!asList || !kb ? (
        <View pointerEvents="box-none" style={{ position: 'absolute', left: 16, right: 16, bottom: (asList ? space : Math.max(sheetH, space)) + 10, flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between' }}>
          <RoundButton icon={asList ? 'map' : 'list'} label={t(asList ? 'map.map' : 'map.list')} onPress={() => { tap(10); Keyboard.dismiss(); setAsList((v) => !v); }} />
          {asList ? null : (
            <View pointerEvents="box-none" style={{ gap: 10 }}>
              {rotated ? <CompassButton heading={mapView?.heading ?? 0} onPress={() => { tap(10); setNorth((n) => n + 1); }} /> : null}
              <ZoomButtons
                onZoom={(by) => { tap(8); touched.current = true; mapRef.current?.zoomTap(by); }}
                onHoldStart={(dir) => { tap(8); touched.current = true; mapRef.current?.zoomHoldStart(dir); }}
                onHoldStop={() => { mapRef.current?.zoomHoldStop(); }}
              />
              <RoundButton icon="locate" label={t('map.me')} busy={status === 'loading'} onPress={() => { tap(10); locate(true); }} />
            </View>
          )}
        </View>
      ) : null}
      {asList ? null : sel ? (
        <View pointerEvents="box-none" onLayout={(e) => setSheetH(e.nativeEvent.layout.height + space - 10)} style={{ position: 'absolute', left: 0, right: 0, bottom: space - 8 }}>
          {sameBuilding.length >= 2 ? (
            <View style={{ marginHorizontal: 16, marginBottom: 4, paddingVertical: 6, paddingLeft: 10, paddingRight: 6, borderRadius: 16, backgroundColor: c.bgBase, gap: 6, boxShadow: SHADOW.lift }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingRight: 4 }}>
                <Text style={{ ...type.labelStrong, color: c.textSecondary }}>{t('map.sameBuilding', { n: sameBuilding.length })}</Text>
                <Pressable onPress={() => setSameBuilding([])} hitSlop={8} accessibilityRole="button" accessibilityLabel={t('map.clear')}>
                  <Icon name="close" color={c.textTertiary} size={15} />
                </Pressable>
              </View>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6, paddingRight: 6 }}>
                {sameBuilding.map((item) => {
                  const on = item.id === sel.id;
                  const dotColor = STATUS[scheme][kindOf(item.tone)].icon;
                  return (
                    <Pressable key={item.id} onPress={() => { tap(10); target(item); }}
                      style={({ pressed }) => ({ height: 28, paddingHorizontal: 10, borderRadius: 999, flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: on ? c.brandSoft : c.bgSurface, opacity: dimmed(pressed) })}>
                      <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: dotColor }} />
                      <Text numberOfLines={1} style={{ maxWidth: 140, ...type.labelMedium, color: on ? c.brandSoftFg : c.textPrimary }}>{shortName(item.title)}</Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            </View>
          ) : null}
          <CardDeck
            items={cards}
            index={idx}
            savedIds={savedIds}
            onIndex={swiped}
            onPress={(p) => {
              tap(10);
              Keyboard.dismiss();
              placePageStore.open(p);
              const ctxCity = area && area !== ALL_KZ ? area : '';
              router.push({ pathname: '/place', params: { id: p.id, ...(ctxCity ? { city: ctxCity } : {}) } });
            }}
            onToggleSave={toggleSave}
            onRouteMenu={setRouteFor}
          />
        </View>
      ) : (
        <View onLayout={(e) => setSheetH(e.nativeEvent.layout.height + space - 4)} style={{ position: 'absolute', left: 16, right: 16, bottom: space - 4, padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.bgBase, alignItems: 'center' }}>
          {status === 'loading' ? <AppLoader size="md" color={c.brandPrimary} /> : null}
          <Text style={{ ...type.body, color: c.textPrimary, textAlign: 'center' }}>
            {t(status === 'loading' ? 'map.loading' : status === 'denied' ? 'map.need' : status === 'empty' ? 'place.none' : status === 'error' ? 'scan.error' : status === 'nofix' ? 'map.nofix' : all.length ? 'map.nothing' : 'place.emptyMap')}
          </Text>
          {status === 'denied' || status === 'nofix' || status === 'error' || (status === 'idle' && !all.length) ? (
            <View style={{ alignSelf: 'stretch' }}><PrimaryButton label={t('map.locate')} onPress={() => locate()} /></View>
          ) : null}
        </View>
      )}
      <OptionSheet
        visible={citySheet}
        title={t('prof.city')}
        options={cityOptions}
        value={area}
        onPick={(v) => { tap(10); prefsStore.set({ area: v }); }}
        onClose={() => setCitySheet(false)}
      />
      <OptionSheet
        visible={!!routeFor}
        title={t('map.routePick')}
        options={routeOptions}
        onPick={async (app) => {
          const p = routeFor;
          setRouteFor(null);
          if (p && !(await openRoute(p, app as RouteApp))) Alert.alert(t('place.routeFail'));
        }}
        onClose={() => setRouteFor(null)}
      />
    </View>
  );
}
