import React, { useEffect, useRef, useState } from 'react';
import { Platform, Text, View } from 'react-native';
import MapView, { Marker, PROVIDER_GOOGLE } from 'react-native-maps';
import Constants from 'expo-constants';
import { useTheme } from '../theme/useTheme';
import { MapCanvas } from './PlacesParts';
import type { PlaceMapProps } from './PlaceMap';
import { type } from '../theme/type';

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

export function PlaceMap({ spec, points: found, me, selected = 0, onSelect, width, height, radius = 0, lite, focus: center, bottomPadding = 0, topPadding = 0 }: PlaceMapProps) {
  const { c, scheme } = useTheme();
  const ref = useRef<MapView>(null);
  const points = found;
  const focus = points.length ? points : me ? [me] : [];
  const around = center ? { latitude: center.lat, longitude: center.lon, latitudeDelta: center.delta, longitudeDelta: center.delta } : null;
  const key = around ? `${around.latitude},${around.longitude},${around.latitudeDelta},${center?.n ?? 0}` : focus.map((p) => `${p.lat},${p.lon}`).join(';');
  const region = () => around ?? regionOf(focus);
  useEffect(() => {
    if (!lite && (around || focus.length)) ref.current?.animateToRegion(region(), 350);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  // Жүздеген белгі баяуламауы үшін: алғаш салынған соң суреті қайта жаңартылмайды.
  const many = points.length > 20;
  const [live, setLive] = useState(true);
  useEffect(() => {
    setLive(true);
    const timer = setTimeout(() => setLive(false), 1500);
    return () => clearTimeout(timer);
  }, [points.length, scheme]);
  if (!ready) return <MapCanvas spec={spec} width={width} height={height} radius={radius} />;
  return (
    <View style={{ width: width as any, height, borderRadius: radius, overflow: 'hidden' }}>
      <MapView
        ref={ref}
        // lite режимі аймақ өзгерісін елемейді, сондықтан жаңа нәтижеде қайта құрылады.
        key={lite ? key : 'full'}
        provider={Platform.OS === 'android' ? PROVIDER_GOOGLE : undefined}
        style={{ flex: 1 }}
        initialRegion={around || focus.length ? region() : { latitude: 48.0, longitude: 67.0, latitudeDelta: 18, longitudeDelta: 30 }}
        liteMode={lite}
        customMapStyle={scheme === 'dark' ? [...DARK, ...CLEAN] : CLEAN}
        showsPointsOfInterests={false}
        showsIndoors={false}
        showsUserLocation
        showsMyLocationButton={false}
        toolbarEnabled={false}
        mapPadding={{ top: topPadding, left: 0, right: 0, bottom: bottomPadding }}
      >
        {points.map((p, i) => {
          const sel = i === selected;
          const s = sel ? 34 : many ? 18 : 28;
          return (
            <Marker key={`${p.id}-${sel}-${scheme}`} coordinate={{ latitude: p.lat, longitude: p.lon }} anchor={{ x: 0.5, y: 0.5 }} onPress={() => onSelect?.(i)}
              tracksViewChanges={!many || sel || live} zIndex={sel ? 10 : 1}>
              <View style={{ width: s, height: s, borderRadius: 999, borderWidth: many && !sel ? 3 : 2, borderColor: many && !sel ? c.bgBase : c.brandPrimary, backgroundColor: sel || many ? c.brandPrimary : c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
                {sel || !many ? <Text style={{ ...type.labelStrong, color: sel ? c.textOnBrand : c.brandPrimary }}>{many ? '✓' : i + 1}</Text> : null}
              </View>
            </Marker>
          );
        })}
      </MapView>
    </View>
  );
}
