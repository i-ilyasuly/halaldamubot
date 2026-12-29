import React from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Status } from '../src/components/Status';
import { RowTile } from '../src/components/Tile';
import { getLang } from '../src/i18n';
import { GUIDE, GuideMark } from '../src/profile/guide';
import { ProfileTopBar } from '../src/profile/ProfileParts';
import { type } from '../src/theme/type';
import { useTheme } from '../src/theme/useTheme';

/** Белгінің өзі мен мағынасы: қосымшада қалай көрінсе, мұнда да дәл солай тұрады. */
function Marks({ title, items }: { title: string; items: GuideMark[] }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 10 }}>
      <Text accessibilityRole="header" style={{ ...type.title, color: c.textPrimary }}>{title}</Text>
      <View style={{ borderRadius: 18, backgroundColor: c.bgSurface, paddingHorizontal: 14 }}>
        {items.map((m, i) => (
          <View key={m.kind} style={{ paddingVertical: 12, gap: 6, borderTopWidth: i ? 1 : 0, borderColor: c.borderDefault }}>
            <Status kind={m.kind} />
            <Text style={{ ...type.body, color: c.textPrimary }}>{m.text}</Text>
          </View>
        ))}
      </View>
    </View>
  );
}

export default function Guide() {
  const { c } = useTheme();
  const g = GUIDE[getLang()];
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title="Guide" />
      <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 16, paddingBottom: 40, gap: 24 }}>
        <Text style={{ ...type.chat, color: c.textSecondary }}>{g.lead}</Text>
        <View style={{ gap: 10 }}>
          <Text accessibilityRole="header" style={{ ...type.title, color: c.textPrimary }}>{g.use}</Text>
          {g.blocks.map((b) => (
            <View key={b.title} style={{ borderRadius: 18, backgroundColor: c.bgSurface, padding: 14, gap: 8 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                <RowTile icon={b.icon} tint={b.tint} />
                <Text style={{ flex: 1, ...type.heading, color: c.textPrimary }}>{b.title}</Text>
              </View>
              {b.lines.map((l) => <Text key={l} style={{ ...type.body, color: c.textPrimary }}>{l}</Text>)}
            </View>
          ))}
        </View>
        <Marks title={g.certTitle} items={g.cert} />
        <Marks title={g.foodTitle} items={g.food} />
        <Text style={{ ...type.body, color: c.textSecondary }}>{g.note}</Text>
      </ScrollView>
    </View>
  );
}
