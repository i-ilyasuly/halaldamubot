import React, { useRef, useState } from 'react';
import { Image, Linking, Pressable, Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t } from '../i18n';
import { Actions, AnswerCard, CardActions, CardModel, toneColors, Tone } from './AnswerCard';
import { Chip } from './Chip';
import { FadeIn } from './FadeIn';
import { ThinkingPill } from '../thinking/ThinkingPill';
import { toCardModel } from './cardModel';
import { FailedBlock, ErrorCard, NotInDb } from '../states/StateParts';
import { AskLocationCard, PlacesResult } from '../places/PlacesParts';
import type { AgentItem } from '../api/client';
import type { Message } from '../chat/types';
import { RichText, StreamingText } from '../chat/RichText';
import { CITIES } from '../places/cities';

export function UserBubble({ text, photos }: { text: string; photos?: string[] }) {
  const { c } = useTheme();
  return (
    <View style={{ alignItems: 'flex-end', gap: 6 }}>
      {photos?.length ? (
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          {photos.map((u, i) => <Image key={u + i} source={{ uri: u }} style={{ width: 120, height: 120, borderRadius: 14 }} />)}
        </View>
      ) : null}
      {text ? (
        <View style={{ maxWidth: '82%', backgroundColor: c.bubbleUser, borderRadius: 20, paddingVertical: 8, paddingHorizontal: 14 }}>
          <Text selectable style={{ ...type.chat, color: c.textPrimary }}>{text}</Text>
        </View>
      ) : null}
    </View>
  );
}

export function AssistantText({ text }: { text: string }) {
  const { c } = useTheme();
  return <Text selectable selectionColor={c.borderStrong} style={{ ...type.chat, color: c.textPrimary }}>{text}</Text>;
}

// Бірнеше нәтиже табылғанда: ықшам тізім, басқанда толық карточка ашылады.
function Choices({ items, onPick }: { items: AgentItem[]; onPick: (i: AgentItem) => void }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 6 }}>
      {items.map((it, i) => {
        const m = toCardModel(it);
        const { bg, fg } = toneColors(c, m.tone as Tone);
        const sub = it.kind === 'company' ? it.address || it.region : it.name;
        const badge = m.tone === 'halal' ? t('card.halal') : m.tone === 'warn' ? t('scan.soon') : m.tone === 'expired' ? t('scan.expired') : m.tone === 'haram' ? t('card.haramShort') : m.tone === 'doubt' ? t('card.doubtShort') : '';
        return (
          <Pressable key={`${it.id}-${i}`} onPress={() => onPick(it)} accessibilityRole="button"
            style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 10, padding: 10, borderRadius: 12, backgroundColor: pressed ? c.bgSurface2 : c.bgSurface })}>
            <Text style={{ ...type.labelStrong, color: c.textTertiary, width: 16, textAlign: 'center' }}>{i + 1}</Text>
            <View style={{ flex: 1, gap: 1 }}>
              <Text numberOfLines={1} style={{ ...type.bodyStrong, color: c.textPrimary }}>{it.title}</Text>
              {sub ? <Text numberOfLines={1} style={{ ...type.label, color: c.textSecondary }}>{sub}</Text> : null}
            </View>
            {badge ? <View style={{ paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8, backgroundColor: bg }}><Text style={{ ...type.labelStrong, color: fg }}>{badge}</Text></View> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

function Links({ links }: { links: { title: string; url: string }[] }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 4 }}>
      {links.map((l) => (
        <Text key={l.url} onPress={() => Linking.openURL(l.url)} numberOfLines={1} style={{ ...type.labelStrong, color: c.brandPrimary }}>↗ {l.title}</Text>
      ))}
    </View>
  );
}

// Іздеу қадамдарында нүктелер ортаға жиналады, қалғанында ортадан сақина жайылады.
const SEARCHING = ['step.searchRun', 'step.web', 'step.placesRun'] as const;
function Busy({ label }: { label: string }) {
  return <ThinkingPill label={label} icon={SEARCHING.some((k) => t(k) === label) ? 'walk' : 'ring'} />;
}

export type ThreadActions = {
  onShareLocation: (question?: string) => void;
  onCity: (city: string) => void;
  onTypeCity: (question?: string) => void;
  onRadius: (i: number) => void;
  onOpenMap: (m: Message, i?: number) => void;
  onRetry: () => void;
  onPick: (i: AgentItem) => void;
  onScan: () => void;
  onReport: () => void;
  onFeedback: (m: Message, v: 'up' | 'down') => void;
  onCopy: (m: Message) => void;
  onShare: (m: Message) => void;
  onMore: (m: Message, y: number) => void;
  onCardButton: (card: CardModel, label: string) => void;
};

export function ChatThread({ messages, busy, actions: a }: { messages: Message[]; busy?: string; actions: ThreadActions }) {
  const seen = useRef(new Set(messages.map((m) => m.id))).current;
  const typing = useRef(new Set<string>()).current;
  const [typed, setTyped] = useState<Record<string, boolean>>({});
  const [fb, setFb] = useState<Record<string, 'up' | 'down'>>({});
  const cardActions = (m: Message): CardActions => ({
    onMore: (y) => a.onMore(m, y),
    onCopy: () => a.onCopy(m),
    onShare: () => a.onShare(m),
    onUp: () => { setFb((f) => ({ ...f, [m.id]: 'up' })); a.onFeedback(m, 'up'); },
    onDown: () => { setFb((f) => ({ ...f, [m.id]: 'down' })); a.onFeedback(m, 'down'); },
    onButton: (label) => m.card && a.onCardButton(m.card, label),
    picked: fb[m.id],
  });
  return (
    <View style={{ gap: 12 }}>
      {messages.map((m) => {
        const fresh = !seen.has(m.id);
        let body: React.ReactNode;
        if (m.role === 'user') body = <UserBubble text={m.text} photos={m.photos} />;
        else if (m.state?.kind === 'failed') body = <FailedBlock onRetry={a.onRetry} />;
        else if (m.state?.kind === 'error') body = <ErrorCard onRetry={a.onRetry} onReport={a.onReport} />;
        else if (m.state?.kind === 'nodb') body = <NotInDb query={m.state.q ?? ''} onScan={a.onScan} />;
        else if (m.places) body = <PlacesResult d={m.places} onRadius={a.onRadius} onOpen={(i) => a.onOpenMap(m, i)} />;
        else {
          const acts = cardActions(m);
          // Осы отырыста жазылып жатқан жауап әріптеп шығады; карточкалар мен түймелер мәтін біткен соң.
          if (m.streaming) typing.add(m.id);
          const live = typing.has(m.id) && !typed[m.id];
          body = (
            <View style={{ gap: 10 }}>
              {m.html ? (live
                ? <StreamingText html={m.html} live={!!m.streaming} onDone={() => setTyped((v) => ({ ...v, [m.id]: true }))} />
                : <RichText html={m.html} />)
                : m.text ? <AssistantText text={m.text} /> : null}
              {m.card && !(live && m.html && !m.streaming) ? <AnswerCard m={m.card} a={acts} /> : null}
              {m.choices ? <Choices items={m.choices} onPick={a.onPick} /> : null}
              {m.links ? <Links links={m.links} /> : null}
              {m.cities ? (
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                  {CITIES.slice(0, 5).map((city) => <Chip key={city} label={city} onPress={() => a.onCity(city)} />)}
                </View>
              ) : null}
              {m.ask ? <AskLocationCard title={t('place.askTitle')} desc={t('place.askDesc')} share={t('place.share')} city={t('place.city')} onShare={() => a.onShareLocation(m.question)} onCity={() => a.onTypeCity(m.question)} /> : null}
              {!m.card && !m.ask && !m.streaming && !(live && m.html) && (m.text || m.html) ? <Actions a={acts} /> : null}
            </View>
          );
        }
        return <FadeIn key={m.id} on={fresh}>{body}</FadeIn>;
      })}
      {busy ? <Busy label={busy} /> : null}
    </View>
  );
}
