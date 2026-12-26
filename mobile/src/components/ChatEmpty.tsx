import React, { useMemo } from 'react';
import { PixelRatio, useWindowDimensions, View } from 'react-native';
import Animated, { SharedValue, useDerivedValue } from 'react-native-reanimated';
import { show } from '../theme/motion';
import { t } from '../i18n';
import { bandCenter, layoutText, Line, shineLine } from '../thinking/model';
import { ShineText, useShineClock } from '../thinking/Thinking';

function Row({ line, block, center }: { line: Line; block: number; center: SharedValue<number> }) {
  // Жолдар ортаға тураланған: сәуле екеуінің үстімен бір тік сызық болып өтеді.
  const own = useDerivedValue(() => center.get() - (block - line.textEm) / 2);
  return <ShineText line={line} center={own} />;
}

// Бос чат: тек сәлемдесу сөзі, ойлану жазуындай жарық жүгіреді (Патша 2026-12-26). Пернетақта ашылса, сөз кішірейеді.
export function ChatEmpty({ compact }: { compact: boolean }) {
  const { width: screen, fontScale } = useWindowDimensions();
  const label = t('chat.greeting');
  const { lines, block } = useMemo(() => {
    const parts = (compact ? [label] : label.replace('! ', '!\n').split('\n')).map(layoutText);
    const block = Math.max(...parts.map((p) => p.width));
    const em = Math.min((compact ? 18 : 30) * Math.min(fontScale, 1.3), (screen - 48) / block);
    const round = PixelRatio.roundToNearestPixel;
    return { block, lines: parts.map((p) => shineLine(p, em, round(em * 1.27), em * 0.98, round)) };
  }, [label, compact, fontScale, screen]);
  const { clock, still } = useShineClock();
  const center = useDerivedValue(() => (still ? block / 2 : bandCenter(clock.get(), block)));
  return (
    <Animated.View entering={show} style={{ alignItems: 'center' }}>
      <View accessible accessibilityRole="text" accessibilityLabel={label} style={{ alignItems: 'center' }}>
        {lines.map((l, i) => <Row key={i} line={l} block={block} center={center} />)}
      </View>
    </Animated.View>
  );
}
