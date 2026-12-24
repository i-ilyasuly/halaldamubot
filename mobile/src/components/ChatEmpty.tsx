import React from 'react';
import { Pressable, Text, View } from 'react-native';
import Animated from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { dimmed, show } from '../theme/motion';
import { font } from '../theme/fonts';
import { type } from '../theme/type';
import { Icon, IconName } from './Icon';
import { t, Key } from '../i18n';

type CardProps = { icon: IconName; title: Key; sub: Key; onPress: () => void; tall?: boolean; wide?: boolean; inverted?: boolean };

// «Бенто» ұсыныстары: сканер — үлкен басты карточка, астында екі кіші, соңында бір жалпақ.
function Card({ icon, title, sub, onPress, tall, wide, inverted }: CardProps) {
  const { c } = useTheme();
  const bg = inverted ? c.tonalBg : c.bgSurface;
  const fg = inverted ? c.tonalFg : c.textPrimary;
  return (
    <View style={{ flex: 1 }}>
      <Pressable onPress={onPress} accessibilityRole="button"
        style={({ pressed }) => ({ borderRadius: 22, padding: 16, gap: 12, backgroundColor: bg, opacity: dimmed(pressed),
          ...(wide ? { flexDirection: 'row', alignItems: 'center', gap: 14 } : { flexGrow: 1, minHeight: tall ? 132 : 124, justifyContent: 'space-between' }) })}>
        <View style={{ width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: inverted ? c.bgBase : c.bgSurface2 }}>
          <Icon name={icon} color={c.textPrimary} size={20} />
        </View>
        <View style={{ gap: 3, ...(wide ? { flex: 1 } : {}) }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 20, color: fg }}>{t(title)}</Text>
          <Text style={{ ...type.label, color: fg, opacity: 0.65 }}>{t(sub)}</Text>
        </View>
        {wide ? <Icon name="chevR" color={c.textTertiary} /> : null}
      </Pressable>
    </View>
  );
}

// Бет тұтасымен бір рет жұмсақ көрінеді: карточкалар кезекпен секіріп шықпайды.
export function ChatEmpty({ onPick, onScan }: { onPick: (text: string) => void; onScan: () => void }) {
  const { c } = useTheme();
  return (
    <Animated.View entering={show} style={{ alignSelf: 'stretch', gap: 10 }}>
      <View style={{ paddingHorizontal: 4, paddingBottom: 14, gap: 6 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 30, lineHeight: 36, color: c.textPrimary }}>{t('chat.greeting').replace('! ', '!\n')}</Text>
        <Text style={{ ...type.chat, color: c.textSecondary }}>{t('chat.subtitle')}</Text>
      </View>
      <View style={{ flexDirection: 'row' }}>
        <Card tall inverted icon="tabScan" title="sg.scan" sub="sg.scanSub" onPress={onScan} />
      </View>
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <Card icon="pin" title="sg.near" sub="sg.nearSub" onPress={() => onPick(t('chat.example3'))} />
        <Card icon="search18" title="sg.ecode" sub="sg.ecodeSub" onPress={() => onPick(t('chat.example2'))} />
      </View>
      <View style={{ flexDirection: 'row' }}>
        <Card wide icon="shield" title="sg.brand" sub="sg.brandSub" onPress={() => onPick(t('chat.example1'))} />
      </View>
    </Animated.View>
  );
}
