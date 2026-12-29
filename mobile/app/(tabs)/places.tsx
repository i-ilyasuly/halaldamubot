import React, { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, BackHandler, FlatList, Keyboard, Platform, Text, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import * as Location from 'expo-location';
import { useTabSpace } from '../../src/components/TabBar';
import { api, ApiItem, ApiPlace } from '../../src/api/client';
import { toPlaceDetail } from '../../src/places/mapPlaces';
import { currentLocation, knownLocation } from '../../src/chat/send';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardHeight } from '../../src/theme/useKeyboardHeight';
import { REF } from '../../src/theme/tokens';
import { CategoryBar, RoundButton, SearchBar, ZoomButtons } from '../../src/places/MapControls';
import { Category, filterPlaces } from '../../src/places/filter';
import { PlaceMap } from '../../src/places/PlaceMap';
import { cityCenter } from '../../src/places/cities';
import { ALL_KZ, prefsStore, usePrefs } from '../../src/prefs';
import { metres } from '../../src/places/address';
import { CardDeck } from '../../src/places/CardDeck';
import { ListCard, placeItem } from '../../src/places/ListCard';
import { toPoints } from '../../src/places/points';
import { MAP_FULL, PrimaryButton } from '../../src/places/PlacesParts';
import { PlaceDetail, placesStore } from '../../src/places/store';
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

// Толық экран карта: жоғарыда іздеу мен санаттар, төменде таңдалған орын, екі шетінде тізім мен «менің орным».
export default function Places() {
  const { c } = useTheme();
  const top = useTopInset();
  const space = useTabSpace();
  const demo = useMemo(isDemo, []);
  const [list, setList] = useState<PlaceDetail[]>([]); // қала бойынша барлық мекеме, жақыннан алысқа
  const [me, setMe] = useState<{ lat: number; lon: number } | null>(null);
  const [status, setStatus] = useState<'idle' | 'loading' | 'denied' | 'nofix' | 'empty' | 'error'>('idle');
  const [pick, setPick] = useState<PlaceDetail | null>(() => placesStore.get()[placesStore.selected()] ?? null);
  // Камера баратын мекеме: картадан, тізімнен не чаттан басылғаны. Карточканы сырғыту камераны үлкейтпейді, тек көрінбей тұрғанына жылжытады.
  const [goal, setGoal] = useState<{ p: PlaceDetail; n: number } | null>(() => (pick ? { p: pick, n: 0 } : null));
  const [zoom, setZoom] = useState<{ by: number; n: number } | undefined>(); // «+» мен «−» батырмалары
  const [reveal, setReveal] = useState<{ lat: number; lon: number; n: number } | undefined>();
  const target = React.useCallback((p: PlaceDetail | null) => { setPick(p); setGoal((v) => (p ? { p, n: (v?.n ?? 0) + 1 } : null)); }, []);
  const base = React.useRef<{ lat: number; lon: number } | null>(null); // тізімнің қашықтықтары осы жерден есептелген
  const loading = React.useRef(false);
  const [cam, setCam] = useState<{ lat: number; lon: number; delta: number; n: number; jump?: boolean } | null>(null); // пайдаланушы өзі сұраған көрініс
  const [start, setStart] = useState<{ lat: number; lon: number; delta: number } | null>(null); // карта салынатын жер: белгілі орын, болмаса қаласы
  const area = usePrefs().area; // профильде таңдалған қала; '' — телефонның орны бойынша
  const loaded = React.useRef<string | null>(null); // тізім қай қаланікі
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
        setList([...r.items, ...(r.unplaced ?? [])].map((p) => toPlaceDetail(own(p))));
        setStatus(r.items.length ? 'idle' : 'empty');
      }
    } catch { setStatus('error'); }
    loading.current = false;
    // Жүктеліп жатқанда қала тағы ауысса, соңғы таңдалғаны алынады.
    if (want !== prefsStore.get().area) locate();
  }, []);
  useEffect(() => { if (loaded.current !== null && loaded.current !== area) { setList([]); setPick(null); setGoal(null); locate(); } }, [area, locate]);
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
    setQuery(''); setCategory('all'); target(null); setAsList(false);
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
    setQuery(v?.query ?? ''); setCategory(v?.category ?? 'all');
  };
  useEffect(() => { if (placesStore.view()) showView(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => placesStore.subscribe(() => { if (!placesStore.view()) return; setGuests(true); showView(); setAsList(false); target(placesStore.get()[placesStore.selected()] ?? null); }), []); // eslint-disable-line react-hooks/exhaustive-deps
  const all = useMemo(() => {
    if (!guests) return list;
    const have = new Set(list.map((p) => p.id));
    return [...list, ...placesStore.get().filter((p) => !have.has(p.id))];
  }, [list, pick, guests]);
  const [far, setFar] = useState<PlaceDetail[]>([]); // осы маңнан табылмаса, бүкіл Қазақстаннан
  const near = useMemo(() => filterPlaces(all, category, query), [all, category, query]);
  useEffect(() => {
    setFar([]);
    const q = query.trim();
    if (q.length < 3 || near.length) return;
    let gone = false;
    const timer = setTimeout(() => {
      api.search(q).then((r) => { if (!gone) setFar(filterPlaces(r.items.map(farPlace).filter((p): p is PlaceDetail => !!p), category, '')); }).catch(() => {});
    }, 450);
    return () => { gone = true; clearTimeout(timer); };
  }, [query, category, near.length]);
  const shown = near.length ? near : far;
  const choose = React.useCallback((p: PlaceDetail) => { Keyboard.dismiss(); setCam(null); target(p); setAsList(false); }, [target]);
  const back = React.useCallback(() => {
    Keyboard.dismiss();
    if (asList) { setAsList(false); return true; }
    if (query) { setQuery(''); return true; }
    return false;
  }, [asList, query]);
  useFocusEffect(React.useCallback(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', back);
    return () => sub.remove();
  }, [back]));

  // Карточкалар нағыз қашықтықпен: ең жақыны бірінші (Патша, 2026-12-28). Тізімде бұрынғыдай жарамдылары алда.
  const cards = useMemo(() => (demo ? [DEMO] : [...shown].sort((a, b) => (a.m ?? Infinity) - (b.m ?? Infinity) || 0)), [demo, shown]);
  const idx = Math.max(0, pick ? cards.findIndex((p) => p.id === pick.id) : 0);
  const sel = cards[idx];
  const swiped = (i: number) => {
    const p = cards[i];
    if (!p) return;
    setPick(p);
    if (typeof p.lat === 'number') setReveal((v) => ({ lat: p.lat as number, lon: p.lon as number, n: (v?.n ?? 0) + 1 }));
  };
  // Нүктесі белгісіз мекеме картада белгісіз қалады, бірақ тізімде мекенжайымен тұрады.
  // Белгілер бір-ақ рет қойылады; санат пен іздеу тек қайсысы көрінетінін айтады.
  const points = useMemo(() => toPoints([...all, ...far].filter((p) => typeof p.lat === 'number' && typeof p.lon === 'number')), [all, far]);
  const only = useMemo(() => (shown.length === all.length ? undefined : new Set(shown.map((p) => p.id))), [shown, all]);
  const spec = demo ? MAP_FULL : { ...MAP_FULL, pins: MAP_FULL.pins.slice(0, Math.min(Math.max(shown.length, 1), MAP_FULL.pins.length)).map((p, i) => ({ ...p, selected: i === idx })) };
  // Іздеу не санат таңдалғанын көрсетпесе, карта сол тізімнің біріншісіне барады.
  const aim = goal && shown.some((p) => p.id === goal.p.id) ? goal.p : (query || far.length) && shown[0] ? shown[0] : null;
  const center = cam ?? (aim && typeof aim.lat === 'number' ? { lat: aim.lat, lon: aim.lon as number, delta: 0.012, n: aim === goal?.p ? goal.n : 0, near: aim === goal?.p } : me ? { ...me, delta: 0.05 } : start ?? undefined);
  const [boxH, setBoxH] = useState<number>(REF.height);
  const [headH, setHeadH] = useState(110);
  const kb = useKeyboardHeight();
  const head = top + 8;
  const city = usePrefs().city;
  const cityLabel = area === ALL_KZ ? t('map.allKzShort') : area || city || '';
  const searchBadge = shown.length > 0 || status !== 'loading' ? (cityLabel ? `${cityLabel} · ${shown.length}` : `${shown.length}`) : undefined;
  return (
    <View style={{ flex: 1, backgroundColor: c.bgSurface2 }}>
      <View style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0, overflow: 'hidden' }} onLayout={(e) => setBoxH(e.nativeEvent.layout.height)}>
        {start || demo ? <PlaceMap spec={spec} points={demo ? [] : points} only={only} me={me ?? undefined} selected={sel?.id} focus={center} reveal={reveal} zoom={zoom} onTouch={() => { touched.current = true; }} onSelect={(id) => { setCam(null); target(shown.find((p) => p.id === id) ?? null); }} topPadding={head + headH} bottomPadding={sheetH} width="100%" height={boxH} /> : null}
      </View>
      {asList ? (
        <View style={{ position: 'absolute', inset: 0, backgroundColor: c.bgBase }}>
          <FlatList data={shown} keyExtractor={(p) => p.id} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false} initialNumToRender={12}
            contentContainerStyle={{ paddingTop: head + headH + 6, paddingHorizontal: 16, paddingBottom: Math.max(kb, space) + 72, gap: 8 }}
            onScrollBeginDrag={() => Keyboard.dismiss()}
            ListHeaderComponent={!near.length && far.length ? <Text style={{ ...type.labelStrong, color: c.textSecondary, paddingVertical: 4 }}>{t('map.far')}</Text> : undefined}
            ListEmptyComponent={<Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t(status === 'loading' ? 'map.loading' : all.length || query ? 'map.nothing' : status === 'denied' ? 'map.need' : status === 'nofix' ? 'map.nofix' : 'map.nothing')}</Text>}
            renderItem={({ item, index }) => <ListCard n={index + 1} item={placeItem(item)} onPress={() => choose(item)} />} />
        </View>
      ) : null}
      <View pointerEvents="box-none" onLayout={(e) => setHeadH(e.nativeEvent.layout.height)} style={{ position: 'absolute', left: 0, right: 0, top: head, gap: 8 }}>
        <SearchBar value={query} badge={searchBadge} onChange={(v) => { setCam(null); setQuery(v); }} onFocus={() => setAsList(true)} onBack={() => { if (!back()) router.navigate('/chat'); }} />
        <CategoryBar value={chip} onChange={(v) => { setCam(null); setCategory(v); }} />
      </View>
      {!asList || !kb ? (
        <View pointerEvents="box-none" style={{ position: 'absolute', left: 16, right: 16, bottom: (asList ? space : Math.max(sheetH, space)) + 14, flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between' }}>
          <RoundButton icon={asList ? 'map' : 'list'} label={t(asList ? 'map.map' : 'map.list')} onPress={() => { Keyboard.dismiss(); setAsList((v) => !v); }} />
          {asList ? null : (
            <View pointerEvents="box-none" style={{ gap: 10 }}>
              <ZoomButtons onZoom={(by) => { touched.current = true; setZoom((v) => ({ by, n: (v?.n ?? 0) + 1 })); }} />
              <RoundButton icon="locate" label={t('map.me')} busy={status === 'loading'} onPress={() => locate(true)} />
            </View>
          )}
        </View>
      ) : null}
      {asList ? null : sel ? (
        <View pointerEvents="box-none" onLayout={(e) => setSheetH(e.nativeEvent.layout.height + space - 4)} style={{ position: 'absolute', left: 0, right: 0, bottom: space + 4 }}>
          <CardDeck items={cards} index={idx} onIndex={swiped} onPress={choose} />
        </View>
      ) : (
        <View onLayout={(e) => setSheetH(e.nativeEvent.layout.height + space + 8)} style={{ position: 'absolute', left: 16, right: 16, bottom: space + 8, padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.bgBase, alignItems: 'center' }}>
          {status === 'loading' ? <ActivityIndicator color={c.brandPrimary} /> : null}
          <Text style={{ ...type.body, color: c.textPrimary, textAlign: 'center' }}>
            {t(status === 'loading' ? 'map.loading' : status === 'denied' ? 'map.need' : status === 'empty' ? 'place.none' : status === 'error' ? 'scan.error' : status === 'nofix' ? 'map.nofix' : all.length ? 'map.nothing' : 'place.emptyMap')}
          </Text>
          {status === 'denied' || status === 'nofix' || status === 'error' || (status === 'idle' && !all.length) ? (
            <View style={{ alignSelf: 'stretch' }}><PrimaryButton label={t('map.locate')} onPress={() => locate()} /></View>
          ) : null}
        </View>
      )}
    </View>
  );
}
