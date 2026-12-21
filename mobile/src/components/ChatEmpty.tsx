import React from 'react';
import { Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { Icon } from './Icon';
import { Chip } from './Chip';
import { t, Key } from '../i18n';

const EXAMPLES: Key[] = ['chat.example1', 'chat.example2', 'chat.example3', 'chat.example4'];

// Figma «Hero»: логотип 64, тақырып 20/26 SemiBold, сипаттама 13/18 (280 енді), 4 мысал чип (аралары 8).
export function ChatEmpty({ onPick }: { onPick: (text: string) => void }) {
  const { c } = useTheme();
  return (
    <View style={{ width: 361, alignItems: 'center', gap: 12 }}>
      <View style={{ width: 64, height: 64, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="check" color="#ffffff" />
      </View>
      <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>{t('chat.greeting')}</Text>
      <Text style={{ width: 280, textAlign: 'center', fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>
        {t('chat.subtitle')}
      </Text>
      <View style={{ paddingTop: 12, gap: 8, alignItems: 'center' }}>
        {EXAMPLES.map((k) => <Chip key={k} label={t(k)} onPress={() => onPick(t(k))} />)}
      </View>
    </View>
  );
}
