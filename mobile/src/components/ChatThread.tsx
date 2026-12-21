import React from 'react';
import { Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { t } from '../i18n';
import { AnswerCard, CardModel } from './AnswerCard';

export type Message = { id: string; role: 'user' | 'assistant'; text: string; card?: CardModel };

// Figma «User bubble»: bubble/user, r18, pad 10×14, Inter Regular 15/22, оңға тураланған.
export function UserBubble({ text }: { text: string }) {
  const { c } = useTheme();
  return (
    <View style={{ alignItems: 'flex-end' }}>
      <View style={{ maxWidth: 300, backgroundColor: c.bubbleUser, borderRadius: 18, paddingVertical: 10, paddingHorizontal: 14 }}>
        <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{text}</Text>
      </View>
    </View>
  );
}

// Жауап — көпіршіксіз қарапайым мәтін (Figma: «Chat» ішіндегі екінші мәтін).
export function AssistantText({ text }: { text: string }) {
  const { c } = useTheme();
  return <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{text}</Text>;
}

// Figma «Status»: 10px жасыл нүкте + 8 + «ҚМДБ базасын тексеруде…» (SemiBold 13/18, secondary).
export function StatusRow({ label }: { label: string }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, height: 18 }}>
      <View style={{ width: 10, height: 10, borderRadius: 999, backgroundColor: c.brandPrimary }} />
      <Text style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{label}</Text>
    </View>
  );
}

function Bar({ w, h }: { w: number; h: number }) {
  const { c } = useTheme();
  return <View style={{ width: w, height: h, borderRadius: 8, backgroundColor: c.bgSurface2 }} />;
}

// Figma «skeleton» жолдары (240/320/180 × 14, аралары 14) және «Skeleton card» (361×84, r14, pad 14, gap 10).
export function ThinkingSkeleton() {
  const { c } = useTheme();
  return (
    <View style={{ gap: 14 }}>
      <StatusRow label={t('chat.checking')} />
      <View style={{ gap: 14, paddingTop: 14 }}>
        <Bar w={240} h={14} /><Bar w={320} h={14} /><Bar w={180} h={14} />
      </View>
      <View style={{ width: '100%', height: 84, borderRadius: 14, backgroundColor: c.bgSurface, padding: 14, gap: 10 }}>
        <Bar w={160} h={12} /><Bar w={280} h={12} /><Bar w={220} h={12} />
      </View>
    </View>
  );
}

export function ChatThread({ messages, loading }: { messages: Message[]; loading: boolean }) {
  return (
    <View style={{ gap: 14 }}>
      {messages.map((m) => (m.role === 'user' ? <UserBubble key={m.id} text={m.text} /> : m.card ? <AnswerCard key={m.id} m={m.card} reportLabel={t('card.report')} /> : <AssistantText key={m.id} text={m.text} />))}
      {loading ? <ThinkingSkeleton /> : null}
    </View>
  );
}
