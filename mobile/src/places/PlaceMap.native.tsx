import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Platform, Text, useWindowDimensions, View } from 'react-native';
import MapView, { Marker, PROVIDER_GOOGLE } from 'react-native-maps';
import Constants from 'expo-constants';
import { useTheme } from '../theme/useTheme';
import { MapCanvas } from './PlacesParts';
import type { MapPoint, PlaceMapProps } from './PlaceMap';
import type { StatusKind } from '../theme/glyphs';
import { ColorScheme } from '../theme/tokens';
import { type } from '../theme/type';
import { metres } from './address';
import { Aim, strayed, zoomFor } from './camera';

export type { MapPoint, PlaceMapProps } from './PlaceMap';

// Android-та кілтсіз құрастырылған APK-да Google картасы құлайды, сондықтан алдын ала тексереміз.
const ready = Platform.OS !== 'android' || !!Constants.expoConfig?.extra?.hasMapsKey;

// Түнгі тақырып. mapId ӘДЕЙІ берілмейді: ол берілсе картаның тегін тарифі ақылыға ауысады.
const DARK = [
  { elementType: 'geometry', stylers: [{ color: '#222826' }] },
  { elementType: 'labels.text.fill', stylers: [{ color: '#aeb3b0' }] },
  { elementType: 'labels.text.stroke', stylers: [{ color: '#0e1110' }] },
  { featureType: 'road', elementType: 'geometry', stylers: [{ color: '#0e1110' }] },
  { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#10201a' }] },
];

// Google-дың өз дүкендері, кафелері мен аялдамалары көрсетілмейді: картада тек халал мекемелер тұрады (Патша 2026-12-26).
const CLEAN = [
  { featureType: 'poi', stylers: [{ visibility: 'off' }] },
  { featureType: 'poi.park', elementType: 'geometry', stylers: [{ visibility: 'on' }] },
  { featureType: 'transit', stylers: [{ visibility: 'off' }] },
];

function regionOf(points: { lat: number; lon: number }[]) {
  const lats = points.map((p) => p.lat);
  const lons = points.map((p) => p.lon);
  const [a, b, c, d] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  return {
    latitude: (a + b) / 2, longitude: (c + d) / 2,
    latitudeDelta: Math.max((b - a) * 1.6, 0.006), longitudeDelta: Math.max((d - c) * 1.6, 0.006),
  };
}

// Картада әр мекеме өз мәртебесінің иконкасымен тұрады (Патша, 2026-12-28). Суреттері дайын: tools/icons/pins.py.
type Mark = { image: number; on: number; z: number };
const MARKS: Record<ColorScheme, Partial<Record<StatusKind, Mark>> & { active: Mark }> = {
  light: {
    active: { image: require('../../assets/map/pin-active-light.png'), on: require('../../assets/map/pin-active-light-on.png'), z: 5 },
    soon: { image: require('../../assets/map/pin-soon-light.png'), on: require('../../assets/map/pin-soon-light-on.png'), z: 4 },
    expired: { image: require('../../assets/map/pin-expired-light.png'), on: require('../../assets/map/pin-expired-light-on.png'), z: 3 },
    stopped: { image: require('../../assets/map/pin-stopped-light.png'), on: require('../../assets/map/pin-stopped-light-on.png'), z: 2 },
  },
  dark: {
    active: { image: require('../../assets/map/pin-active-dark.png'), on: require('../../assets/map/pin-active-dark-on.png'), z: 5 },
    soon: { image: require('../../assets/map/pin-soon-dark.png'), on: require('../../assets/map/pin-soon-dark-on.png'), z: 4 },
    expired: { image: require('../../assets/map/pin-expired-dark.png'), on: require('../../assets/map/pin-expired-dark-on.png'), z: 3 },
    stopped: { image: require('../../assets/map/pin-stopped-dark.png'), on: require('../../assets/map/pin-stopped-dark-on.png'), z: 2 },
  },
};
const ME = require('../../assets/map/me.png');
const MID = { x: 0.5, y: 0.5 };
const KAZAKHSTAN = { latitude: 48.0, longitude: 67.0, latitudeDelta: 18, longitudeDelta: 30 };

/** Бірінің үстіне бірі түссе, жарамдысы жоғарыда тұрады. */
const Dot = React.memo(function Dot({ id, lat, lon, kind, show, scheme, onPress }: { id: string; lat: number; lon: number; kind: StatusKind; show: boolean; scheme: ColorScheme; onPress: (id: string) => void }) {
  const mark = MARKS[scheme][kind] ?? MARKS[scheme].active;
  return <Marker coordinate={{ latitude: lat, longitude: lon }} image={mark.image} anchor={MID} opacity={show ? 1 : 0} zIndex={show ? mark.z : 0} tracksViewChanges={false} onPress={() => { if (show) onPress(id); }} />;
});

// Нөмірі бар дөңгелек (чаттағы шағын карта). Салынып болған соң суреті қайта жаңартылмайды.
function Pin({ p, label, onPress }: { p: MapPoint; label: string; onPress: (id: string) => void }) {
  const { c } = useTheme();
  const [live, setLive] = useState(true);
  useEffect(() => { const timer = setTimeout(() => setLive(false), 1500); return () => clearTimeout(timer); }, []);
  return (
    <Marker coordinate={{ latitude: p.lat, longitude: p.lon }} anchor={MID} onPress={() => onPress(p.id)} tracksViewChanges={live}>
      <View style={{ minWidth: 34, height: 34, paddingHorizontal: label.length > 2 ? 9 : 0, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ ...type.labelStrong, color: c.textOnBrand }}>{label}</Text>
      </View>
    </Marker>
  );
}

/** Экранда бірінің үстіне бірі түсетін нүктелер бір белгіге бірігеді: «1–3». Әйтпесе астындағылары көрінбей қалады. */
function stacks(points: MapPoint[], region: { latitudeDelta: number; longitudeDelta: number }, box: { w: number; h: number }) {
  const squeeze = Math.cos((points[0]?.lat ?? 0) * Math.PI / 180);
  const perDeg = Math.min(box.h / region.latitudeDelta, box.w / (region.longitudeDelta * squeeze)); // dp бір градус ендікке
  const groups: { p: MapPoint; at: number[] }[] = [];
  points.forEach((p, i) => {
    const near = groups.find((g) => Math.hypot((g.p.lat - p.lat) * perDeg, (g.p.lon - p.lon) * squeeze * perDeg) < 30);
    if (near) near.at.push(i + 1); else groups.push({ p, at: [i + 1] });
  });
  return groups.map(({ p, at }) => ({ p, label: at.length > 2 && at[at.length - 1] - at[0] === at.length - 1 ? `${at[0]}–${at[at.length - 1]}` : at.join(', ') }));
}

export function PlaceMap({ spec, points: found, only, me, selected, onSelect, onTouch, width, height, radius = 0, lite, focus: center, bottomPadding = 0, topPadding = 0 }: PlaceMapProps) {
  const { c, scheme } = useTheme();
  const ref = useRef<MapView>(null);
  const points = found;
  const chosen = points.find((p) => p.id === selected);
  const { width: screen } = useWindowDimensions();
  // Шағын картада пайдаланушының өз орны да кадрға кіреді: қай жақта екені көрінуі керек.
  const focus = points.length ? (lite && me ? [...points, me] : points) : me ? [me] : [];
  const around = center ? { latitude: center.lat, longitude: center.lon, latitudeDelta: center.delta, longitudeDelta: center.delta } : null;
  const key = around ? `${around.latitude},${around.longitude},${around.latitudeDelta},${center?.n ?? 0}` : focus.map((p) => `${p.lat},${p.lon}`).join(';');
  const region = () => around ?? regionOf(focus);
  const known = !!around || focus.length > 0;
  const aimOf = (): Aim => { const r = region(); return { lat: r.latitude, lon: r.longitude, dLat: r.latitudeDelta, dLon: r.longitudeDelta }; };
  const cameraOf = (a: Aim) => ({ center: { latitude: a.lat, longitude: a.lon }, zoom: zoomFor(a, screen, height - topPadding - bottomPadding), heading: 0, pitch: 0, altitude: 0 });
  const [up, setUp] = useState(false); // карта салынып бітпей берілген бұйрық орындалмайды: дайын болған соң қайталанады
  // Нысана: камера шынымен сонда барғанша тексеріліп, жолда қалса қайта қойылады. Пайдаланушы картаға тисе, бірден босатылады.
  const goal = useRef<{ a: Aim; until: number } | null>(null);
  const put = () => { const g = goal.current; if (g) ref.current?.setCamera(cameraOf(g.a)); };
  useEffect(() => {
    if (lite || !up || !known) return;
    const a = aimOf();
    goal.current = { a, until: Date.now() + 2600 };
    if (center?.jump) put(); else ref.current?.animateCamera(cameraOf(a), { duration: 350 });
    const checks = [500, 1100, 2400].map((ms) => setTimeout(async () => {
      const g = goal.current;
      if (g?.a !== a) return;
      const now = await ref.current?.getCamera().catch(() => null);
      if (goal.current?.a === a && strayed(a, cameraOf(a).zoom, now)) put();
      if (ms === 2400) goal.current = null;
    }, ms));
    return () => checks.forEach(clearTimeout);
  }, [key, up]); // eslint-disable-line react-hooks/exhaustive-deps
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
  const press = useCallback((id: string) => pick.current?.(id), []);
  if (!ready) return <MapCanvas spec={spec} width={width} height={height} radius={radius} />;
  return (
    <View onTouchStart={lite ? undefined : release} style={{ width: width as any, height, borderRadius: radius, overflow: 'hidden' }}>
      <MapView
        ref={ref}
        // lite режимі аймақ өзгерісін елемейді, сондықтан жаңа нәтижеде қайта құрылады.
        key={lite ? key : 'full'}
        provider={Platform.OS === 'android' ? PROVIDER_GOOGLE : undefined}
        style={{ flex: 1 }}
        {...(lite || !known ? { initialRegion: known ? region() : KAZAKHSTAN } : { initialCamera: cameraOf(aimOf()) })}
        liteMode={lite}
        customMapStyle={scheme === 'dark' ? [...DARK, ...CLEAN] : CLEAN}
        showsPointsOfInterests={false}
        showsIndoors={false}
        onMapReady={() => setUp(true)}
        showsUserLocation
        showsMyLocationButton={false}
        onUserLocationChange={lite ? undefined : (e) => {
          const at = e.nativeEvent.coordinate;
          if (at) setHere((was) => (was && metres(was, { lat: at.latitude, lon: at.longitude }) < 10 ? was : { lat: at.latitude, lon: at.longitude }));
        }}
        toolbarEnabled={false}
        mapPadding={{ top: topPadding, left: 0, right: 0, bottom: bottomPadding }}
      >
        {lite
          ? stacks(points, region(), { w: screen - 32, h: height }).map(({ p, label }) => <Pin key={`${p.id}-${label}-${scheme}`} p={p} label={label} onPress={press} />)
          : points.map((p) => <Dot key={p.id} id={p.id} lat={p.lat} lon={p.lon} kind={p.kind} scheme={scheme} show={p.id !== selected && (!only || only.has(p.id))} onPress={press} />)}
        {chosen && !lite ? <Marker key={`${chosen.id}-on-${scheme}`} coordinate={{ latitude: chosen.lat, longitude: chosen.lon }} image={(MARKS[scheme][chosen.kind] ?? MARKS[scheme].active).on} anchor={MID} tracksViewChanges={false} zIndex={10} onPress={() => press(chosen.id)} /> : null}
        {here && !lite ? <Marker coordinate={{ latitude: here.lat, longitude: here.lon }} image={ME} anchor={MID} tracksViewChanges={false} zIndex={1} tappable={false} /> : null}
      </MapView>
    </View>
  );
}
