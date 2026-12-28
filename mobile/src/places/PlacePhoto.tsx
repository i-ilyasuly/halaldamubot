import React, { useState } from 'react';
import { Image, View } from 'react-native';
import { useTheme } from '../theme/useTheme';

// Сайттағы суреттің шағын көшірмесі бар (300×300, 5–20 КБ); толығы 700 КБ-қа дейін барады.
const small = (url: string) => url.replace(/(-scaled)?(\.\w+)$/, '-300x300$2');
const noSmall = new Set<string>(); // шағыны жоқтар: келесі жолы бірден толығы сұралады, әйтпесе әр карточка екі секунд бос тұрады

/** Мекеменің базадағы суреті. Жоқ болса не ашылмаса, бос орны көрініп тұрады (Патша, 2026-12-26). Жаңа мекемеге key беріңіз. */
export function PlacePhoto({ url, size }: { url?: string; size: number }) {
  const { c } = useTheme();
  const [step, setStep] = useState(() => (url && noSmall.has(url) ? 1 : 0)); // 0 — шағыны, 1 — толығы, 2 — ашылмады
  return (
    <View style={{ width: size, height: size, borderRadius: 14, overflow: 'hidden', backgroundColor: c.bgSurface2, borderWidth: 1, borderColor: c.borderDefault }}>
      {url && step < 2 ? <Image key={step} source={{ uri: step ? url : small(url) }} onError={() => { if (!step) noSmall.add(url); setStep((s) => s + 1); }} resizeMode="cover" style={{ width: '100%', height: '100%' }} accessibilityIgnoresInvertColors /> : null}
    </View>
  );
}
