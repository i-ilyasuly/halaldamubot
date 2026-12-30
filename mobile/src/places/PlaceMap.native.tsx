import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Platform, Text, useWindowDimensions, View } from 'react-native';
import MapView, { Marker, PROVIDER_GOOGLE } from 'react-native-maps';
import Constants from 'expo-constants';
import { font } from '../theme/fonts';
import { STATUS } from '../theme/status';
import { useTheme } from '../theme/useTheme';
import { MapCanvas } from './PlacesParts';
import type { MapPoint, PlaceMapProps } from './PlaceMap';
import type { StatusKind } from '../theme/glyphs';
import { ColorScheme } from '../theme/tokens';
import { metres } from './address';
import { Aim, aimAt, strayed, zoomFor } from './camera';
import { CLUSTER_ZOOM, clusterFocus, clusterPoints, MapCluster } from './clusters';
import { tap } from './haptics';
import { ME, pinOf } from './pins';
import { NAMED, Tag } from './Tag';
import { project, TAG, TAG_ON, tagOf, TagSide } from './tags';
import { TagAt, useTags } from './useTags';

export type { MapPoint, PlaceMapProps } from './PlaceMap';

// Android-та кілтсіз құрастырылған APK-да Google картасы құлайды, сондықтан алдын ала тексереміз.
const ready = Platform.OS !== 'android' || !!Constants.expoConfig?.extra?.hasMapsKey;

// Күндізгі тыныш палитра: сары тасжол мен қанық жасыл саябақ алынып тасталды — халал белгілер мен атаулар анық оқылады.
// mapId ӘДЕЙІ берілмейді: ол берілсе картаның тегін тарифі ақылыға ауысады.
const LIGHT = [
  { elementType: 'geometry', stylers: [{ color: '#f2f4f3' }] },
  { featureType: 'landscape.man_made', elementType: 'geometry', stylers: [{ color: '#eaeeec' }] },
  { featureType: 'landscape.natural', elementType: 'geometry', stylers: [{ color: '#eef1ef' }] },
  { featureType: 'poi.park', elementType: 'geometry', stylers: [{ color: '#e2eae4' }] },
  { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#cbe1ec' }] },
  { featureType: 'water', elementType: 'labels.text.fill', stylers: [{ color: '#638291' }] },
  { featureType: 'road', elementType: 'geometry.fill', stylers: [{ color: '#ffffff' }] },
  { featureType: 'road', elementType: 'geometry.stroke', stylers: [{ color: '#dfe4e2' }] },
  { featureType: 'road.arterial', elementType: 'geometry.fill', stylers: [{ color: '#ffffff' }] },
  { featureType: 'road.arterial', elementType: 'geometry.stroke', stylers: [{ color: '#d0d7d4' }] },
  { featureType: 'road.highway', elementType: 'geometry.fill', stylers: [{ color: '#f7f8f7' }] },
  { featureType: 'road.highway', elementType: 'geometry.stroke', stylers: [{ color: '#c1cac6' }] },
  { featureType: 'road', elementType: 'labels.icon', stylers: [{ visibility: 'off' }] },
  { elementType: 'labels.text.fill', stylers: [{ color: '#4b5450' }] },
  { elementType: 'labels.text.stroke', stylers: [{ color: '#ffffff' }] },
  { featureType: 'road', elementType: 'labels.text.fill', stylers: [{ color: '#66706c' }] },
  { featureType: 'administrative.locality', elementType: 'labels.text.fill', stylers: [{ color: '#2d3632' }] },
  { featureType: 'administrative.neighborhood', elementType: 'labels.text.fill', stylers: [{ color: '#6f7975' }] },
];

// Түнгі навигациялық палитра: жер қою, жолдар сатылы ашығырақ (жергілікті → негізгі → тасжол).
const DARK = [
  { elementType: 'geometry', stylers: [{ color: '#151918' }] },
  { featureType: 'landscape.man_made', elementType: 'geometry', stylers: [{ color: '#1a1f1e' }] },
  { featureType: 'poi.park', elementType: 'geometry', stylers: [{ color: '#18241d' }] },
  { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#11222b' }] },
  { featureType: 'water', elementType: 'labels.text.fill', stylers: [{ color: '#557382' }] },
  { featureType: 'road', elementType: 'geometry.fill', stylers: [{ color: '#202624' }] },
  { featureType: 'road', elementType: 'geometry.stroke', stylers: [{ color: '#131716' }] },
  { featureType: 'road.arterial', elementType: 'geometry.fill', stylers: [{ color: '#2a322f' }] },
  { featureType: 'road.arterial', elementType: 'geometry.stroke', stylers: [{ color: '#171c1a' }] },
  { featureType: 'road.highway', elementType: 'geometry.fill', stylers: [{ color: '#36403c' }] },
  { featureType: 'road.highway', elementType: 'geometry.stroke', stylers: [{ color: '#1d2422' }] },
  { featureType: 'road', elementType: 'labels.icon', stylers: [{ visibility: 'off' }] },
  { elementType: 'labels.text.fill', stylers: [{ color: '#8b9490' }] },
  { elementType: 'labels.text.stroke', stylers: [{ color: '#101413' }] },
  { featureType: 'road', elementType: 'labels.text.fill', stylers: [{ color: '#7a8480' }] },
  { featureType: 'administrative.locality', elementType: 'labels.text.fill', stylers: [{ color: '#b8c1bd' }] },
];

// Google-дың өз дүкендері, кафелері мен аялдамалары көрсетілмейді: картада тек халал мекемелер тұрады (Патша 2026-12-26).
const CLEAN = [
  { featureType: 'poi', stylers: [{ visibility: 'off' }] },
  { featureType: 'poi.park', elementType: 'geometry', stylers: [{ visibility: 'on' }] },
  { featureType: 'transit', stylers: [{ visibility: 'off' }] },
];
const MAP_STYLE = { light: [...CLEAN, ...LIGHT], dark: [...CLEAN, ...DARK] };

const MID = { x: 0.5, y: 0.5 };
type Look = { lat: number; lon: number; zoom: number; heading: number; pitch: number };
const KAZAKHSTAN = { latitude: 48.0, longitude: 67.0, latitudeDelta: 18, longitudeDelta: 30 };

/** Бірінің үстіне бірі түссе, жарамдысы жоғарыда тұрады. */
const Dot = React.memo(function Dot({ id, lat, lon, kind, show, scheme, onPress }: { id: string; lat: number; lon: number; kind: StatusKind; show: boolean; scheme: ColorScheme; onPress: (id: string) => void }) {
  const mark = pinOf(scheme, kind);
  return <Marker coordinate={{ latitude: lat, longitude: lon }} image={mark.image} anchor={MID} opacity={show ? 1 : 0} zIndex={show ? mark.z : 0} tracksViewChanges={false} onPress={() => { if (show) onPress(id); }} />;
});

/**
 * Атауы жазылған белгі. Кітапхана оның суретін қорабы орналасқан сәтте, ішіндегі иконкасы мен жазуы әлі орнына тұрмай
 * салады, сосын сол суреттің (Bitmap) үстінен қайта салады; Google оны көбіне байқамай, белгі бос қорап болып қалатын
 * (Патшаның телефоны, 2026-12-28). Сондықтан кітапхананың өз бақылауы өшірулі, ал қораптың ені REDRAW уақыттарында 1 dp
 * өзгереді: әр өзгеріс — ішіндегісі дайын тұрған жаңа сурет. Біріншісіне дейін белгі көрінбейді, орнында иконкасы тұрады.
 */
const REDRAW = [90, 600];
const Named = React.memo(function Named({ p, on, side = 'right', scheme, onPress }: { p: MapPoint; on?: boolean; side?: TagSide; scheme: ColorScheme; onPress: (id: string) => void }) {
  const [step, setStep] = useState(0);
  useEffect(() => { const timers = REDRAW.map((ms, i) => setTimeout(() => setStep(i + 1), ms)); return () => timers.forEach(clearTimeout); }, []);
  const { w } = tagOf(p.title, on), { at, h } = on ? TAG_ON : TAG, box = w + 1 + (step % 2); // шеттегі бос 1–2 dp
  const left = side === 'left';
  return (
    <Marker coordinate={{ latitude: p.lat, longitude: p.lon }} anchor={{ x: (left ? box - at : at) / box, y: 0.5 }} opacity={step ? 1 : 0} zIndex={on ? 10 : p.kind === 'active' ? 7 : 6} tracksViewChanges={false} onPress={() => onPress(p.id)}>
      <View collapsable={false} style={{ width: box, height: h, alignItems: left ? 'flex-end' : 'flex-start' }}><Tag title={p.title} kind={p.kind} scheme={scheme} on={on} side={side} /></View>
    </Marker>
  );
});

/** Алыс көріністегі санды кластер белгісі: Android-та бос қалмауы үшін REDRAW 1 dp әдісімен салынады. */
const ClusterPin = React.memo(function ClusterPin({ cl, scheme, onPress }: { cl: MapCluster; scheme: ColorScheme; onPress: (cl: MapCluster) => void }) {
  const [step, setStep] = useState(0);
  useEffect(() => { const timers = REDRAW.map((ms, i) => setTimeout(() => setStep(i + 1), ms)); return () => timers.forEach(clearTimeout); }, []);
  const sz = cl.count >= 100 ? 44 : cl.count >= 10 ? 38 : 34;
  const box = sz + 1 + (step % 2);
  const bg = cl.activeCount > 0 ? STATUS[scheme].active.icon : STATUS[scheme].none.icon;
  const ring = scheme === 'dark' ? '#151918' : '#ffffff';
  return (
    <Marker coordinate={{ latitude: cl.lat, longitude: cl.lon }} anchor={MID} opacity={step ? 1 : 0} zIndex={8} tracksViewChanges={false} onPress={() => { tap(12); onPress(cl); }}>
      <View collapsable={false} style={{ width: box, height: sz, alignItems: 'center', justifyContent: 'center' }}>
        <View style={{ width: sz, height: sz, borderRadius: sz / 2, backgroundColor: bg, borderWidth: 2, borderColor: ring, alignItems: 'center', justifyContent: 'center' }}>
          <Text allowFontScaling={false} style={{ fontFamily: font.bold, fontSize: cl.count >= 100 ? 12 : 13, lineHeight: 16, color: '#ffffff' }}>{cl.count}</Text>
        </View>
      </View>
    </Marker>
  );
});

/** Атаулардың саны көп, бәрін бір сәтте салса, карта сол кезде селт етіп қатады. Сондықтан тұрғандары орнында қалып, жаңалары
 *  аз-аздан, саусақ картада жоқ кезде ғана қосылады (Патша, 2026-12-29). */
const BATCH = 3, EVERY = 48;
const keyOf = (v: TagAt) => `${v.p.id}:${v.side}`;
function useSteady(want: TagAt[], held: React.RefObject<boolean>): TagAt[] {
  const [live, setLive] = useState<TagAt[]>([]);
  const has = useRef(live);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const keys = new Set(want.map(keyOf));
    const step = () => {
      if (held.current) { timer = setTimeout(step, EVERY); return; }
      const kept = has.current.filter((v) => keys.has(keyOf(v))), have = new Set(kept.map(keyOf));
      const fresh = want.filter((v) => !have.has(keyOf(v)));
      if (!fresh.length && kept.length === has.current.length) return;
      has.current = [...kept, ...fresh.slice(0, BATCH)];
      setLive(has.current);
      if (fresh.length > BATCH) timer = setTimeout(step, EVERY);
    };
    step();
    return () => clearTimeout(timer);
  }, [want, held]);
  return live;
}
/** Бүкіл Қазақстан таңдалса, екі мыңнан аса белгі бөліп-бөліп қойылады: экран қатып тұрмайды. */
const CHUNK = 250;
function useChunks<T>(all: T[]): T[] {
  const [n, setN] = useState(CHUNK);
  useEffect(() => {
    if (n >= all.length) return;
    const timer = setTimeout(() => setN((v) => v + CHUNK), 60);
    return () => clearTimeout(timer);
  }, [n, all]);
  return useMemo(() => (n >= all.length ? all : all.slice(0, n)), [all, n]);
}

export function PlaceMap({ spec, points, only, me, selected, onSelect, onTouch, onViewChange, onClusterFocus, width, height, radius = 0, lite, focus: center, reveal, zoom, north, bottomPadding = 0, topPadding = 0 }: PlaceMapProps) {
  const { scheme } = useTheme();
  const ref = useRef<MapView>(null);
  const { width: screen } = useWindowDimensions();
  // Шағын картада пайдаланушының өз орны да кадрға кіреді: қай жақта екені көрінуі керек.
  const focus = points.length ? (lite && me ? [...points, me] : points) : me ? [me] : [];
  const key = center ? `${center.lat},${center.lon},${center.delta},${center.n ?? 0}` : focus.map((p) => `${p.lat},${p.lon}`).join(';');
  const known = !!center || focus.length > 0;
  const aimOf = (): Aim => (center ? { lat: center.lat, lon: center.lon, dLat: center.delta, dLon: center.delta } : aimAt(focus));
  const [look, setLook] = useState<Look | null>(null); // атаулар осы көрініске есептелген
  const now = useRef<Look | null>(null);                // карта қазір қарап тұрған жер
  const held = useRef(false);                           // саусақ картада тұр
  const viewCb = useRef(onViewChange);
  viewCb.current = onViewChange;
  const looked = () => ref.current?.getCamera().then((v) => {
    if (typeof v?.zoom !== 'number') return;
    const at: Look = { lat: v.center.latitude, lon: v.center.longitude, zoom: v.zoom, heading: v.heading ?? 0, pitch: v.pitch ?? 0 };
    now.current = at;
    held.current = false;
    viewCb.current?.({ lat: at.lat, lon: at.lon, zoom: at.zoom, heading: at.heading });
    // Атаулар экраннан асыра салынған: карта жарты экрандай ғана жылжыса, ештеңе қайта есептелмейді.
    setLook((was) => {
      if (!was || Math.abs(was.zoom - at.zoom) > 0.05 || Math.abs(was.heading - at.heading) > 2) return at;
      const { x, y } = project(was)(at);
      return Math.abs(x) < screen * 0.5 && Math.abs(y) < height * 0.4 ? was : at;
    });
  }).catch(() => {});
  const cameraOf = (a: Aim) => ({ center: { latitude: a.lat, longitude: a.lon }, zoom: zoomFor(a, screen, height - topPadding - bottomPadding), heading: 0, pitch: 0, altitude: 0 });
  const [up, setUp] = useState(false); // карта салынып бітпей берілген бұйрық орындалмайды: дайын болған соң қайталанады
  // Нысана: камера шынымен сонда барғанша тексеріліп, жолда қалса қайта қойылады. Пайдаланушы картаға тисе, бірден босатылады.
  const goal = useRef<{ a: Aim; until: number } | null>(null);
  const put = () => { const g = goal.current; if (g) ref.current?.setCamera(cameraOf(g.a)); };
  useEffect(() => {
    if (lite || !up || !known) return;
    const a = aimOf();
    // Белгіні басу үшін картаны өзі үлкейтіп алған болса, қайта кішірейтілмейді.
    const closer = center?.near && now.current ? 2 ** Math.min(0, cameraOf(a).zoom - now.current.zoom) : 1;
    a.dLat *= closer; a.dLon *= closer;
    goal.current = { a, until: Date.now() + 2600 };
    if (center?.jump) put(); else ref.current?.animateCamera(cameraOf(a), { duration: 350 });
    const checks = [500, 1100, 2400].map((ms) => setTimeout(async () => {
      const g = goal.current;
      if (g?.a !== a) return;
      const cur = await ref.current?.getCamera().catch(() => null);
      if (goal.current?.a === a && strayed(a, cameraOf(a).zoom, cur)) put();
      if (ms === 2400) goal.current = null;
    }, ms));
    return () => checks.forEach(clearTimeout);
  }, [key, up]); // eslint-disable-line react-hooks/exhaustive-deps
  // Карточка сырғытылғанда таңдалған мекеме көрініп тұрса, карта қозғалмайды; көрінбесе, үлкейтуі сақталып, соған жылжиды.
  useEffect(() => {
    const at = now.current;
    if (!reveal || !at || lite) return;
    const { x, y } = project(at)(reveal);
    if (x > 40 - screen / 2 && x < screen / 2 - 90 && Math.abs(y) < (height - topPadding - bottomPadding) / 2 - 24) return;
    goal.current = null;
    ref.current?.animateCamera({ center: { latitude: reveal.lat, longitude: reveal.lon }, zoom: at.zoom, heading: at.heading, pitch: at.pitch, altitude: 0 }, { duration: 350 });
  }, [reveal?.n]); // eslint-disable-line react-hooks/exhaustive-deps
  // «+» мен «−»: қатарынан жылдам басылса, әр басу алдыңғысының үстіне қосылады.
  const next = useRef<{ zoom: number; until: number } | null>(null);
  useEffect(() => {
    const at = now.current;
    if (!zoom || !at || lite) return;
    const from = next.current && Date.now() < next.current.until ? next.current.zoom : at.zoom;
    const to = Math.min(20, Math.max(4, from + zoom.by));
    next.current = { zoom: to, until: Date.now() + 600 };
    goal.current = null;
    ref.current?.animateCamera({ zoom: to }, { duration: 260 });
  }, [zoom?.n]); // eslint-disable-line react-hooks/exhaustive-deps
  // Компас басылса, карта солтүстікке түзеледі.
  useEffect(() => {
    if (!north || lite || !up) return;
    goal.current = null;
    ref.current?.animateCamera({ heading: 0, pitch: 0 }, { duration: 280 });
  }, [north, lite, up]);
  // Төменгі карточка шығып, картаның ашық бөлігі өзгерсе, кітапхана жүріп бара жатқан камераны тоқтатып тастайды: нысанаға қайта қоямыз.
  useEffect(() => { if (up && goal.current && Date.now() < goal.current.until) put(); }, [topPadding, bottomPadding, height]); // eslint-disable-line react-hooks/exhaustive-deps
  // Өз орнының айналасы: көк нүктенің өзін Google жылжытады, шеңбері он метрден көп жүргенде соңынан барады.
  const [here, setHere] = useState(me);
  useEffect(() => { if (me) setHere(me); }, [me]);
  const release = () => { goal.current = null; onTouch?.(); };
  // Белгі — дайын сурет (бір мәртебенің бәріне бір бума), ал санат пен іздеу оларды тек көрсетеді не жасырады.
  // Бұрын әр белгі бөлек салынып, санат ауысқанда жүздегені қайта салынатын: карта содан қататын (Патша, 2026-12-26).
  const pick = useRef(onSelect);
  pick.current = onSelect;
  const press = useCallback((id: string) => { tap(10); pick.current?.(id); }, []);
  const clusterCb = useRef(onClusterFocus);
  clusterCb.current = onClusterFocus;
  const pressCluster = useCallback((cl: MapCluster) => {
    const at = clusterFocus(cl);
    if (clusterCb.current) { clusterCb.current(at); return; }
    ref.current?.animateCamera(cameraOf({ lat: at.lat, lon: at.lon, dLat: at.delta, dLon: at.delta }), { duration: 350 });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Алыс көріністе (zoom < 10.5, нүкте > 25) санды кластерлер: Бүкіл Қазақстанда да 60 FPS сақталады.
  const visible = useMemo(() => (only ? points.filter((p) => only.has(p.id)) : points), [points, only]);
  const clustered = !lite && !!look && look.zoom < CLUSTER_ZOOM && visible.length > 25;
  const clusters = useMemo(() => (clustered && look ? clusterPoints(visible, look.zoom) : []), [clustered, visible, look?.zoom]); // eslint-disable-line react-hooks/exhaustive-deps

  // Шағын карта жылжымайды, сондықтан қайда қарап тұрғаны есептен белгілі.
  const still = lite && known ? aimOf() : null;
  const { tags: want, chosen } = useTags({ points: clustered ? [] : points, only, me, selected: lite ? undefined : selected, view: still ? { lat: still.lat, lon: still.lon, zoom: zoomFor(still, screen - 32, height) } : look, w: lite ? screen - 32 : screen, h: height, lite });
  // Камера әр тоқтаған сайын жүздеген иконка қайта салыстырылмауы үшін.
  const tags = useSteady(want, held);
  const placed = useChunks(clustered ? [] : points);
  const dots = useMemo(() => placed.map((p) => <Dot key={p.id} id={p.id} lat={p.lat} lon={p.lon} kind={p.kind} scheme={scheme} show={!only || only.has(p.id)} onPress={press} />), [placed, only, scheme, press]);
  if (!ready) return <MapCanvas spec={spec} width={width} height={height} radius={radius} />;
  return (
    <View onTouchStart={lite ? undefined : () => { held.current = true; release(); }} onTouchEnd={lite ? undefined : (e) => { held.current = e.nativeEvent.touches.length > 0; }} onTouchCancel={() => { held.current = false; }} style={{ width: width as any, height, borderRadius: radius, overflow: 'hidden' }}>
      <MapView
        ref={ref}
        // lite режимі аймақ өзгерісін елемейді, сондықтан жаңа нәтижеде қайта құрылады.
        key={lite ? key : 'full'}
        provider={Platform.OS === 'android' ? PROVIDER_GOOGLE : undefined}
        style={{ flex: 1 }}
        {...(still ? { initialRegion: { latitude: still.lat, longitude: still.lon, latitudeDelta: still.dLat, longitudeDelta: still.dLon } } : !known ? { initialRegion: KAZAKHSTAN } : { initialCamera: cameraOf(aimOf()) })}
        liteMode={lite}
        customMapStyle={MAP_STYLE[scheme]}
        showsPointsOfInterests={false}
        showsIndoors={false}
        onMapReady={() => { setUp(true); if (!lite) looked(); }}
        onRegionChangeComplete={lite ? undefined : looked}
        showsUserLocation
        showsMyLocationButton={false}
        onUserLocationChange={lite ? undefined : (e) => {
          const at = e.nativeEvent.coordinate;
          if (at) setHere((was) => (was && metres(was, { lat: at.latitude, lon: at.longitude }) < 10 ? was : { lat: at.latitude, lon: at.longitude }));
        }}
        toolbarEnabled={false}
        mapPadding={{ top: topPadding, left: 0, right: 0, bottom: bottomPadding }}
      >
        {clustered ? clusters.map((cl) => (
          cl.single
            ? <Dot key={cl.single.id} id={cl.single.id} lat={cl.single.lat} lon={cl.single.lon} kind={cl.single.kind} scheme={scheme} show onPress={press} />
            : <ClusterPin key={`${cl.id}-${scheme}`} cl={cl} scheme={scheme} onPress={pressCluster} />
        )) : (
          <>
            {dots}
            {tags.map(({ p, side }) => <Named key={`${p.id}-${side}-${scheme}`} p={p} side={side} scheme={scheme} onPress={press} />)}
            {!chosen ? null : NAMED.has(chosen.kind)
              ? <Named key={`${chosen.id}-on-${scheme}`} p={chosen} on scheme={scheme} onPress={press} />
              : <Marker key={`${chosen.id}-on-${scheme}`} coordinate={{ latitude: chosen.lat, longitude: chosen.lon }} image={pinOf(scheme, chosen.kind).on} anchor={MID} tracksViewChanges={false} zIndex={10} onPress={() => press(chosen.id)} />}
          </>
        )}
        {here && !lite ? <Marker coordinate={{ latitude: here.lat, longitude: here.lon }} image={ME} anchor={MID} tracksViewChanges={false} zIndex={1} tappable={false} /> : null}
      </MapView>
    </View>
  );
}
