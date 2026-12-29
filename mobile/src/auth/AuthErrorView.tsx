import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Glyph } from '../components/Glyph';
import { Icon } from '../components/Icon';
import { t } from '../i18n';
import { font } from '../theme/fonts';
import { useTheme } from '../theme/useTheme';
import { useTopInset } from '../theme/useTopInset';
import { AUTH_THEME } from './authTheme';

export function AuthErrorView({
  message,
  onRetry,
  onBack,
  busy,
}: {
  message?: string;
  onRetry: () => void;
  onBack: () => void;
  busy?: boolean;
}) {
  const { c, scheme } = useTheme();
  const at = AUTH_THEME[scheme];
  const top = useTopInset();
  const ins = useSafeAreaInsets();
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ paddingTop: top + 8, paddingHorizontal: 20, height: top + 52, justifyContent: 'center' }}>
        <Pressable
          onPress={onBack}
          accessibilityRole="button"
          accessibilityLabel={t('prof.back')}
          hitSlop={8}
          style={({ pressed }) => ({
            width: 40,
            height: 40,
            borderRadius: 999,
            backgroundColor: pressed ? c.borderDefault : c.bgSurface,
            alignItems: 'center',
            justifyContent: 'center',
          })}
        >
          <Icon name="chevL20" color={c.textPrimary} />
        </Pressable>
      </View>
      <View style={{ flex: 1, paddingHorizontal: 24, alignItems: 'center', justifyContent: 'center', gap: 16 }}>
        <View style={{ width: 80, height: 80, borderRadius: 26, backgroundColor: at.errSoft, alignItems: 'center', justifyContent: 'center' }}>
          <Glyph name="info-circle" color={at.errFg} size={36} />
        </View>
        <View style={{ gap: 6, alignItems: 'center' }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 22, lineHeight: 28, color: c.textPrimary, textAlign: 'center' }}>
            {t('auth.errTitle')}
          </Text>
          <Text style={{ fontFamily: font.regular, fontSize: 14, lineHeight: 20, color: c.textSecondary, textAlign: 'center', maxWidth: 300 }}>
            {message || t('auth.errSub')}
          </Text>
        </View>
      </View>
      <View style={{ paddingHorizontal: 24, paddingBottom: Math.max(ins.bottom, 16) + 8, gap: 8 }}>
        <Pressable
          onPress={onRetry}
          disabled={busy}
          accessibilityRole="button"
          style={({ pressed }) => ({
            height: 52,
            borderRadius: 999,
            backgroundColor: at.greenBtn,
            alignItems: 'center',
            justifyContent: 'center',
            opacity: busy ? 0.65 : pressed ? 0.9 : 1,
          })}
        >
          <Text style={{ fontFamily: font.semibold, fontSize: 15, color: at.greenBtnFg }}>{t('auth.retry')}</Text>
        </Pressable>
        <Pressable
          onPress={onBack}
          accessibilityRole="button"
          style={({ pressed }) => ({
            height: 44,
            borderRadius: 999,
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: pressed ? c.bgSurface : 'transparent',
          })}
        >
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: c.textSecondary }}>{t('auth.backToLogin')}</Text>
        </Pressable>
      </View>
    </View>
  );
}
