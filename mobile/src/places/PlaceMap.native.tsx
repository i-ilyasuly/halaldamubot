import React, { useEffect, useRef } from 'react';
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

function regionOf(points: { lat: number; lon: number }[]) {
  const lats = points.map((p) => p.lat);
  const lons = points.map((p) => p.lon);
  const [a, b, c, d] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  return {
    latitude: (a + b) / 2, longitude: (c + d) / 2,
    latitudeDelta: Math.max((b - a) * 1.6, 0.006), longitudeDelta: Math.max((d - c) * 1.6, 0.006),
  };
}

export function PlaceMap({ spec, points: found, me, selected = 0, onSelect, width, height, radius = 0, lite, bottomPadding = 0 }: PlaceMapProps) {
  const { c, scheme } = useTheme();
  const ref = useRef<MapView>(null);
  const points = found;
  const focus = points.length ? points : me ? [me] : [];
  const key = focus.map((p) => `${p.lat},${p.lon}`).join(';');
  useEffect(() => {
    if (!lite && focus.length) ref.current?.animateToRegion(regionOf(focus), 300);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!ready) return <MapCanvas spec={spec} width={width} height={height} radius={radius} />;
  return (
    <View style={{ width: width as any, height, borderRadius: radius, overflow: 'hidden' }}>
      <MapView
        ref={ref}
        // lite режимі аймақ өзгерісін елемейді, сондықтан жаңа нәтижеде қайта құрылады.
        key={lite ? key : 'full'}
        provider={Platform.OS === 'android' ? PROVIDER_GOOGLE : undefined}
        style={{ flex: 1 }}
        initialRegion={focus.length ? regionOf(focus) : { latitude: 48.0, longitude: 67.0, latitudeDelta: 18, longitudeDelta: 30 }}
        liteMode={lite}
        customMapStyle={scheme === 'dark' ? DARK : []}
        showsUserLocation
        showsMyLocationButton={false}
        toolbarEnabled={false}
        mapPadding={{ top: 0, left: 0, right: 0, bottom: bottomPadding }}
      >
        {points.map((p, i) => {
          const sel = i === selected;
          const s = sel ? 34 : 28;
          return (
            <Marker key={`${p.id}-${sel}`} coordinate={{ latitude: p.lat, longitude: p.lon }} anchor={{ x: 0.5, y: 0.5 }} onPress={() => onSelect?.(i)}>
              <View style={{ width: s, height: s, borderRadius: 999, borderWidth: 2, borderColor: c.brandPrimary, backgroundColor: sel ? c.brandPrimary : c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ ...type.labelStrong, color: sel ? c.textOnBrand : c.brandPrimary }}>{i + 1}</Text>
              </View>
            </Marker>
          );
        })}
      </MapView>
    </View>
  );
}
