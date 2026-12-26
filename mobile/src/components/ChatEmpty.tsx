import React from 'react';
import { Text } from 'react-native';
import Animated from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { show } from '../theme/motion';
import { font } from '../theme/fonts';
import { type } from '../theme/type';
import { t } from '../i18n';

// Бос чат: тек сәлемдесу сөзі (Патша 2026-12-26: ұсыныс блоктары алынды). Пернетақта ашылса, сөз кішірейеді.
export function ChatEmpty({ compact }: { compact: boolean }) {
  const { c } = useTheme();
  return (
    <Animated.View entering={show} style={{ alignItems: 'center' }}>
      <Text style={{ ...(compact ? type.title : { fontFamily: font.semibold, fontSize: 30, lineHeight: 38 }), color: c.textPrimary, textAlign: 'center' }}>
        {compact ? t('chat.greeting') : t('chat.greeting').replace('! ', '!\n')}
      </Text>
    </Animated.View>
  );
}
