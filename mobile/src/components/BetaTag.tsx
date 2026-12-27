import React from 'react';
import { Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { type } from '../theme/type';
import { t } from '../i18n';

/** «Бета»: сканер әлі сынақта, пайдаланушы одан мінсіз нәтиже күтпеуі керек (Патша, 2026-12-27). */
export function BetaTag({ size = 'tab', ring }: { size?: 'tab' | 'note'; ring?: string }) {
  const { c } = useTheme();
  const small = size === 'tab';
  return (
    <View style={{ height: small ? 15 : 20, paddingHorizontal: small ? 4.5 : 7, borderRadius: 999, alignItems: 'center', justifyContent: 'center', backgroundColor: c.warnBg,
      ...(ring ? { height: 18, borderWidth: 1.5, borderColor: ring } : {}) }}>
      <Text allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: small ? 9 : 12, lineHeight: small ? 12 : 16, color: c.warnFg }}>{t('scan.beta')}</Text>
    </View>
  );
}

/** Сканер бетінің жоғарғы ортасында: белгі мен бір ауыз ескерту. */
export function BetaNote() {
  const top = useSafeAreaInsets().top;
  return (
    <View pointerEvents="none" style={{ position: 'absolute', left: 62, right: 62, top: top + 8, height: 40, alignItems: 'center', justifyContent: 'center' }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 7, height: 32, paddingLeft: 6, paddingRight: 12, borderRadius: 999, backgroundColor: 'rgba(0,0,0,0.55)' }}>
        <BetaTag size="note" />
        <Text numberOfLines={1} style={{ ...type.labelStrong, color: '#ffffff', flexShrink: 1 }}>{t('scan.betaNote')}</Text>
      </View>
    </View>
  );
}
