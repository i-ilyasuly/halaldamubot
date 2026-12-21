import React from 'react';
import { Image, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { t } from '../i18n';
import { Actions, AnswerCard, CardActions, CardModel } from './AnswerCard';
import { LegacyAnswer } from '../menu/MenuParts';
import { FailedBlock, ErrorCard, NotInDb } from '../states/StateParts';
import { Step, StepsBlock } from '../steps/StepsParts';
import { AskLocationCard, PlacesData, PlacesResult } from '../places/PlacesParts';

export type Message = { id: string; role: 'user' | 'assistant'; text: string; card?: CardModel; ask?: boolean; places?: PlacesData; state?: { kind: 'failed' | 'error' | 'nodb'; q?: string }; legacy?: 'plain' | 'hl'; photos?: string[] };

// Figma «User bubble»: bubble/user, r18, pad 10×14, Inter Regular 15/22, оңға тураланған.
export function UserBubble({ text, photos }: { text: string; photos?: string[] }) {
  const { c } = useTheme();
  return (
    <View style={{ alignItems: 'flex-end', gap: 6 }}>
      {photos?.length ? (
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          {photos.map((u, i) => <Image key={u + i} source={{ uri: u }} style={{ width: 96, height: 96, borderRadius: 16 }} />)}
        </View>
      ) : null}
      {text ? <View style={{ maxWidth: 300, backgroundColor: c.bubbleUser, borderRadius: 18, paddingVertical: 10, paddingHorizontal: 14 }}>
        <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{text}</Text>
      </View> : null}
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
export function ThinkingSkeleton({ steps, open }: { steps?: Step[]; open?: boolean }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 14 }}>
      {steps?.length ? <StepsBlock steps={steps} open={open} /> : <StatusRow label={t('chat.checking')} />}
      <View style={{ gap: 14, paddingTop: 14 }}>
        <Bar w={240} h={14} /><Bar w={320} h={14} /><Bar w={180} h={14} />
      </View>
      <View style={{ width: '100%', height: 84, borderRadius: 14, backgroundColor: c.bgSurface, padding: 14, gap: 10 }}>
        <Bar w={160} h={12} /><Bar w={280} h={12} /><Bar w={220} h={12} />
      </View>
    </View>
  );
}

export type ThreadActions = { onShare?: () => void; onCity?: () => void; onRadius?: (i: number) => void; onOpen?: () => void; onRetry?: () => void; onOffline?: () => void; onReport?: () => void; onScan?: () => void; onAsk?: () => void; onRetype?: () => void; card?: (m: CardModel) => CardActions };

export function ChatThread({ messages, loading, actions, steps, stepsOpen }: { messages: Message[]; loading: boolean; actions?: ThreadActions; steps?: Step[]; stepsOpen?: boolean }) {
  return (
    <View style={{ gap: 14 }}>
      {messages.map((m) => {
        if (m.role === 'user') return <UserBubble key={m.id} text={m.text} photos={m.photos} />;
        if (m.state?.kind === 'failed') return <FailedBlock key={m.id} onRetry={actions?.onRetry} onOffline={actions?.onOffline} />;
        if (m.state?.kind === 'error') return <ErrorCard key={m.id} onRetry={actions?.onRetry} onReport={actions?.onReport} />;
        if (m.state?.kind === 'nodb') return <NotInDb key={m.id} query={m.state.q ?? ''} onScan={actions?.onScan} onAsk={actions?.onAsk} onRetype={actions?.onRetype} />;
        if (m.legacy) return <View key={m.id} style={{ gap: 14 }}><LegacyAnswer highlight={m.legacy === 'hl'} /><Actions reportLabel={t('card.report')} /></View>;
        if (m.card) return <AnswerCard key={m.id} m={m.card} reportLabel={t('card.report')} a={actions?.card?.(m.card)} />;
        if (m.ask) {
          return (
            <View key={m.id} style={{ gap: 14 }}>
              <AssistantText text={m.text} />
              <AskLocationCard title={t('place.askTitle')} desc={t('place.askDesc')} share={t('place.share')} city={t('place.city')} onShare={actions?.onShare} onCity={actions?.onCity} />
            </View>
          );
        }
        if (m.places) return <PlacesResult key={m.id} d={m.places} onRadius={actions?.onRadius} onOpen={actions?.onOpen} />;
        return <AssistantText key={m.id} text={m.text} />;
      })}
      {loading ? <ThinkingSkeleton steps={steps} open={stepsOpen} /> : null}
    </View>
  );
}
