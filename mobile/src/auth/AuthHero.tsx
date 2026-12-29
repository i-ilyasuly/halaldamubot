import React, { useEffect, useRef } from 'react';
import { Animated, Easing, Image, Pressable, ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { Glyph } from '../components/Glyph';
import { t } from '../i18n';
import { SHADOW } from '../theme/shadow';
import { font } from '../theme/fonts';
import { useTheme } from '../theme/useTheme';
import { AUTH_THEME } from './authTheme';

const LOGO = require('../../assets/icon.png');

export function AuthHero({ slide, onSlide }: { slide: number; onSlide: (i: number) => void }) {
  const { width } = useWindowDimensions();
  const { c, scheme } = useTheme();
  const at = AUTH_THEME[scheme];
  const scrollRef = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const floatAnim = useRef(new Animated.Value(0)).current;
  const userTouched = useRef(false);

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(floatAnim, { toValue: 1, duration: 2200, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
        Animated.timing(floatAnim, { toValue: 0, duration: 2200, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [floatAnim]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ x: slide * width, animated: true });
  }, [slide, width]);

  useEffect(() => {
    const id = setInterval(() => {
      if (!userTouched.current) onSlide((slide + 1) % 4);
    }, 5000);
    return () => clearInterval(id);
  }, [slide, onSlide]);

  const dy = floatAnim.interpolate({ inputRange: [0, 1], outputRange: [0, -6] });
  const dyAlt = floatAnim.interpolate({ inputRange: [0, 1], outputRange: [-4, 4] });
  const next = () => {
    userTouched.current = true;
    onSlide((slide + 1) % 4);
  };

  const cardShadow = { boxShadow: SHADOW.card };
  const softShadow = { boxShadow: SHADOW.bar };

  return (
    <ScrollView
      ref={scrollRef}
      horizontal
      pagingEnabled
      showsHorizontalScrollIndicator={false}
      scrollEventThrottle={16}
      onScrollBeginDrag={() => { userTouched.current = true; }}
      onMomentumScrollEnd={(e) => {
        const idx = Math.round(e.nativeEvent.contentOffset.x / Math.max(width, 1));
        if (idx >= 0 && idx < 4 && idx !== slide) onSlide(idx);
      }}
      style={{ flex: 1 }}
      contentContainerStyle={{ alignItems: 'center' }}
    >
      {/* Слайд 0: Halal ma? сәлемдесу */}
      <Pressable onPress={next} style={{ width, flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 24 }}>
        <View style={{ width: 256, height: 256, borderRadius: 999, backgroundColor: at.halo, alignItems: 'center', justifyContent: 'center' }}>
          <Animated.View style={{ width: 112, height: 112, borderRadius: 30, overflow: 'hidden', backgroundColor: '#ffffff', borderWidth: 1, borderColor: c.borderDefault, transform: [{ translateY: dy }], ...cardShadow }}>
            <Image source={LOGO} style={{ width: '100%', height: '100%' }} resizeMode="cover" />
          </Animated.View>
        </View>
        <Animated.View style={{ position: 'absolute', top: '20%', left: '11%', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', gap: 6, transform: [{ translateY: dyAlt }], ...cardShadow }}>
          <Glyph name="verify" color={at.greenFg} size={15} />
          <Text style={{ fontFamily: font.semibold, fontSize: 12, color: at.greenFg }}>{t('auth.badgeQmdb')}</Text>
        </Animated.View>
        <Animated.View style={{ position: 'absolute', bottom: '20%', right: '10%', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', gap: 6, transform: [{ translateY: dy }], ...cardShadow }}>
          <Text style={{ fontSize: 13 }}>👋</Text>
          <Text style={{ fontFamily: font.semibold, fontSize: 12, color: c.textPrimary }}>{t('auth.badgeHi')}</Text>
        </Animated.View>
        <Animated.View style={{ position: 'absolute', bottom: '28%', left: '10%', width: 38, height: 38, borderRadius: 14, backgroundColor: at.greenSoft, alignItems: 'center', justifyContent: 'center', transform: [{ translateY: dyAlt }], ...cardShadow }}>
          <Glyph name="shield-tick" color={at.greenFg} size={18} />
        </Animated.View>
      </Pressable>

      {/* Слайд 1: Бір сұрақпен сертификат */}
      <Pressable onPress={next} style={{ width, flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 28 }}>
        <View style={{ width: '100%', gap: 12 }}>
          <Animated.View style={{ alignSelf: 'flex-end', maxWidth: '78%', paddingHorizontal: 16, paddingVertical: 10, borderRadius: 20, backgroundColor: at.greenSoft, transform: [{ translateY: dy }] }}>
            <Text style={{ fontFamily: font.regular, fontSize: 14, color: c.textPrimary }}>{t('auth.slide1Q')}</Text>
          </Animated.View>
          <Animated.View style={{ padding: 14, borderRadius: 22, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, gap: 8, transform: [{ translateY: dyAlt }], ...cardShadow }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textPrimary }}>«Bahandi»</Text>
              <View style={{ paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, backgroundColor: at.greenSoft, flexDirection: 'row', alignItems: 'center', gap: 4 }}>
                <Glyph name="verify" color={at.greenFg} size={12} />
                <Text style={{ fontFamily: font.semibold, fontSize: 11, color: at.greenFg }}>{t('status.active')}</Text>
              </View>
            </View>
            <Text style={{ fontFamily: font.regular, fontSize: 12, color: c.textSecondary }}>{t('auth.slide1Meta')}</Text>
          </Animated.View>
        </View>
      </Pressable>

      {/* Слайд 2: Сканер */}
      <Pressable onPress={next} style={{ width, flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 32 }}>
        <View style={{ width: 220, height: 220, borderRadius: 32, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center', gap: 12, ...cardShadow }}>
          <View style={{ width: 64, height: 64, borderRadius: 18, backgroundColor: at.greenSoft, alignItems: 'center', justifyContent: 'center' }}>
            <Glyph name="scan" color={at.greenFg} size={34} />
          </View>
          <View style={{ alignItems: 'center', gap: 4 }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textPrimary }}>{t('auth.slide2Title')}</Text>
            <View style={{ paddingHorizontal: 10, paddingVertical: 3, borderRadius: 999, backgroundColor: at.greenSoft, flexDirection: 'row', alignItems: 'center', gap: 4 }}>
              <Glyph name="tick-circle" color={at.greenFg} size={12} />
              <Text style={{ fontFamily: font.semibold, fontSize: 11, color: at.greenFg }}>{t('status.allowed')}</Text>
            </View>
          </View>
          <View style={{ position: 'absolute', top: 12, left: 12, width: 20, height: 20, borderTopWidth: 3, borderLeftWidth: 3, borderTopLeftRadius: 8, borderColor: at.greenIcon }} />
          <View style={{ position: 'absolute', top: 12, right: 12, width: 20, height: 20, borderTopWidth: 3, borderRightWidth: 3, borderTopRightRadius: 8, borderColor: at.greenIcon }} />
          <View style={{ position: 'absolute', bottom: 12, left: 12, width: 20, height: 20, borderBottomWidth: 3, borderLeftWidth: 3, borderBottomLeftRadius: 8, borderColor: at.greenIcon }} />
          <View style={{ position: 'absolute', bottom: 12, right: 12, width: 20, height: 20, borderBottomWidth: 3, borderRightWidth: 3, borderBottomRightRadius: 8, borderColor: at.greenIcon }} />
        </View>
      </Pressable>

      {/* Слайд 3: Карта */}
      <Pressable onPress={next} style={{ width, flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 28 }}>
        <View style={{ width: '100%', height: 220, borderRadius: 28, backgroundColor: at.greenSoft, borderWidth: 1, borderColor: c.borderDefault, overflow: 'hidden', ...cardShadow }}>
          <View style={{ position: 'absolute', top: 68, left: -20, right: -20, height: 10, backgroundColor: scheme === 'dark' ? 'rgba(255,255,255,0.06)' : 'rgba(255,255,255,0.55)', transform: [{ rotate: '14deg' }] }} />
          <View style={{ position: 'absolute', top: 120, left: -20, right: -20, height: 8, backgroundColor: scheme === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(255,255,255,0.45)', transform: [{ rotate: '-10deg' }] }} />
          <View style={{ position: 'absolute', top: -20, bottom: -20, left: '34%', width: 9, backgroundColor: scheme === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(255,255,255,0.48)' }} />
          <Animated.View style={{ position: 'absolute', left: 18, top: 28, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', gap: 5, transform: [{ translateY: dy }], ...softShadow }}>
            <Glyph name="verify" color={at.greenFg} size={13} />
            <Text style={{ fontFamily: font.semibold, fontSize: 12, color: at.greenFg }}>Bahandi · 350 м</Text>
          </Animated.View>
          <Animated.View style={{ position: 'absolute', right: 18, top: 72, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', gap: 5, transform: [{ translateY: dyAlt }], ...softShadow }}>
            <Glyph name="location" color={c.blue} size={13} />
            <Text style={{ fontFamily: font.semibold, fontSize: 12, color: c.blue }}>{t('auth.slide3City')}</Text>
          </Animated.View>
          <View style={{ position: 'absolute', left: 16, right: 16, bottom: 16, padding: 10, borderRadius: 16, backgroundColor: c.bgBase, flexDirection: 'row', alignItems: 'center', gap: 10, ...softShadow }}>
            <View style={{ width: 36, height: 36, borderRadius: 12, backgroundColor: at.greenSoft, alignItems: 'center', justifyContent: 'center' }}>
              <Glyph name="verify" color={at.greenFg} size={18} />
            </View>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 13, color: c.textPrimary }}>{t('auth.slide3CardTitle')}</Text>
              <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 11, color: c.textSecondary }}>{t('auth.slide3CardSub')}</Text>
            </View>
          </View>
        </View>
      </Pressable>
    </ScrollView>
  );
}
