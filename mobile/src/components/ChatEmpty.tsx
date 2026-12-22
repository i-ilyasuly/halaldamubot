import React from 'react';
import { Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { Icon } from './Icon';
import { Chip } from './Chip';
import { t, Key } from '../i18n';
import { type } from '../theme/type';

const EXAMPLES: Key[] = ['chat.example1', 'chat.example2', 'chat.example3', 'chat.example4'];

// Figma «Hero»: логотип 64, тақырып 20/26 SemiBold, сипаттама 13/18 (280 енді), 4 мысал чип (аралары 8).
export function ChatEmpty({ onPick }: { onPick: (text: string) => void }) {
  const { c } = useTheme();
  return (
    <View style={{ alignSelf: 'stretch', alignItems: 'center', gap: 10 }}>
      <View style={{ width: 52, height: 52, borderRadius: 999, backgroundColor: c.brandPrimary, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="check" color={c.textOnBrand} size={28} />
      </View>
      <Text style={{ ...type.title, color: c.textPrimary }}>{t('chat.greeting')}</Text>
      <Text style={{ width: 280, textAlign: 'center', ...type.label, color: c.textSecondary }}>
        {t('chat.subtitle')}
      </Text>
      <View style={{ paddingTop: 8, gap: 6, alignItems: 'center' }}>
        {EXAMPLES.map((k) => <Chip key={k} label={t(k)} onPress={() => onPick(t(k))} />)}
      </View>
    </View>
  );
}
