import React, { ComponentRef, useRef, useState } from 'react';
import { Image, LayoutChangeEvent, Linking, Pressable, Text, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';
import { useTheme } from '../theme/useTheme';
import { QUICK } from '../theme/motion';
import { type } from '../theme/type';
import { t } from '../i18n';
import { Actions, AnswerCard, CardActions, CardModel, Tone } from './AnswerCard';
import { Chip } from './Chip';
import { Thinking } from '../thinking/Thinking';
import { toCardModel } from './cardModel';
import { fmtDist } from '../places/mapPlaces';
import { FailedBlock, ErrorCard, NotInDb } from '../states/StateParts';
import { AskLocationCard, OutlineButton, PlaceRow, PlacesResult } from '../places/PlacesParts';
import { branchParts, rowAddress, sameBrand } from '../places/address';
import { Icon } from './Icon';
import type { AgentItem } from '../api/client';
import type { Message } from '../chat/types';
import type { Turn } from '../chat/turns';
import { RichText, StreamingText } from '../chat/RichText';
import { LINE } from '../chat/answerStyle';
import { CITIES } from '../places/cities';

/** Жауап мәтіні экран шетінен 24 dp, карточкалар мен кесте 16 dp (Gemini скриншотындағыдай). */
const INSET = 8;

// Жіберу қимылындағы көпіршік пен чаттағысы дәл бірдей болуы керек: өлшемдері осы жерде ғана.
export const BUBBLE = { edge: 16, radius: 20, padX: 14, padY: 8, photo: 120, gap: 6, max: (screen: number) => (screen - 32) * 0.82 } as const;

const PIN = '📍';

export function BubbleText({ text }: { text: string }) {
  const { c } = useTheme();
  // «Менің орным» хабарламасы: белгісі смайлик емес, иконка.
  if (text.startsWith(PIN)) {
    return (
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: BUBBLE.padY, paddingHorizontal: BUBBLE.padX }}>
        <Icon name="pin" color={c.halalFg} size={17} />
        <Text style={{ ...type.chat, color: c.textPrimary, flexShrink: 1 }}>{text.slice(PIN.length).trim()}</Text>
      </View>
    );
  }
  return <Text style={{ ...type.chat, color: c.textPrimary, paddingVertical: BUBBLE.padY, paddingHorizontal: BUBBLE.padX }}>{text}</Text>;
}

/** Басып тұрған көпіршіктің экрандағы орны. */
export type Spot = { top: number; bottom: number };

export function UserBubble({ m, flying, held, onHold, onPhoto }: { m: Message; flying?: boolean; held?: boolean; onHold: (m: Message, at: Spot) => void; onPhoto: (uri: string) => void }) {
  const { c } = useTheme();
  const ref = useRef<ComponentRef<typeof View>>(null);
  const hold = () => ref.current?.measureInWindow((_x, y, _w, h) => onHold(m, { top: y, bottom: y + h }));
  return (
    <View style={{ alignItems: 'flex-end', gap: BUBBLE.gap }}>
      {m.photos?.length ? (
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          {m.photos.map((u, i) => (
            <Pressable key={u + i} onPress={() => onPhoto(u)} accessibilityRole="imagebutton" accessibilityLabel={t('photo.open')}>
              <Image source={{ uri: u }} style={{ width: BUBBLE.photo, height: BUBBLE.photo, borderRadius: 14 }} />
            </Pressable>
          ))}
        </View>
      ) : null}
      {m.text ? (
        <Pressable ref={ref} onLongPress={hold} delayLongPress={350} accessibilityHint={t('own.hint')}
          style={{ maxWidth: '82%', backgroundColor: held ? c.borderDefault : c.bubbleUser, borderRadius: BUBBLE.radius, opacity: flying ? 0 : 1 }}>
          <BubbleText text={m.text} />
        </Pressable>
      ) : null}
    </View>
  );
}

export function AssistantText({ text }: { text: string }) {
  const { c } = useTheme();
  return <Text selectable selectionColor={c.select} style={{ ...LINE, color: c.textPrimary }}>{text}</Text>;
}

const FIRST = 6; // одан көбі «Тағы N» арқылы ашылады

// Бірнеше нәтиже: ықшам тізім, басқанда толық карточка ашылады. Бір желінің филиалдарында атауы бірдей,
// сондықтан бірінші орында көшесі тұрады (Патша, 2026-12-26).
function Choices({ items, onPick, onNearest }: { items: AgentItem[]; onPick: (i: AgentItem) => void; onNearest: () => Promise<void> }) {
  const { c } = useTheme();
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const branches = sameBrand(items);
  const shown = all ? items : items.slice(0, items.length <= FIRST + 1 ? items.length : FIRST);
  const placed = items.filter((it) => it.kind === 'company' && typeof it.lat === 'number').length;
  const sorted = items.some((it) => it.distance_m !== undefined);
  return (
    <View style={{ gap: 6 }}>
      {shown.map((it, i) => {
        const m = toCardModel(it);
        const badge = m.tone === 'halal' ? t('scan.halal') : m.tone === 'warn' ? t('scan.soon') : m.tone === 'expired' ? t('scan.expired') : m.tone === 'haram' ? t('card.haramShort') : m.tone === 'doubt' ? t('card.doubtShort') : '';
        const dist = it.distance_m === undefined ? '' : fmtDist(it.distance_m);
        const at = it.kind === 'company' ? branchParts(it.address || it.region) : { street: '', name: '' };
        const row = it.kind !== 'company' ? { title: it.title, sub: it.name }
          : branches ? { title: at.street, sub: [dist, at.name, it.date_end ? t('place.until', { d: it.date_end }) : ''].filter(Boolean).join(' · ') }
            : { title: it.title, sub: [dist, rowAddress(it.address || it.region)].filter(Boolean).join(' · ') };
        return <PlaceRow key={`${it.id}-${i}`} n={i + 1} compact item={{ ...row, tone: m.tone as Tone, badge }} onPress={() => onPick(it)} />;
      })}
      {shown.length < items.length ? <OutlineButton small label={t('place.more', { n: items.length - shown.length })} onPress={() => setAll(true)} /> : null}
      {placed > 1 && !sorted ? (
        <Pressable disabled={busy} onPress={() => { setBusy(true); onNearest().finally(() => setBusy(false)); }} accessibilityRole="button"
          style={({ pressed }) => ({ height: 36, borderRadius: 999, flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', backgroundColor: c.halalBg, opacity: busy || pressed ? 0.6 : 1 })}>
          <Icon name="locate" color={c.halalFg} size={16} />
          <Text style={{ ...type.bodyStrong, color: c.halalFg }}>{t('place.toMe')}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

function Links({ links }: { links: { title: string; url: string }[] }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 4 }}>
      {links.map((l) => (
        <Text key={l.url} onPress={() => Linking.openURL(l.url)} numberOfLines={1} style={{ ...type.labelStrong, color: c.link }}>↗ {l.title}</Text>
      ))}
    </View>
  );
}

// Іздеу қадамдарында нүктелер ортаға жиналады, қалғанында ортадан сақина жайылады.
const SEARCHING = ['step.searchRun', 'step.web', 'step.placesRun'] as const;
function Busy({ label }: { label: string }) {
  return <Thinking label={label} icon={SEARCHING.some((k) => t(k) === label) ? 'walk' : 'ring'} />;
}

export type ThreadActions = {
  onShareLocation: (question?: string) => void;
  onCity: (city: string) => void;
  onTypeCity: (question?: string) => void;
  onRadius: (m: Message, i: number) => void;
  onOpenMap: (m: Message, i?: number) => void;
  onRetry: () => void;
  onPick: (i: AgentItem) => void;
  onNearest: (m: Message) => Promise<void>;
  onScan: () => void;
  onReport: () => void;
  onFeedback: (m: Message, v: 'up' | 'down') => void;
  onCopy: (m: Message) => void;
  onShare: (m: Message) => void;
  onMore: (m: Message, y: number) => void;
  onHold: (m: Message, at: Spot) => void;
  onPhoto: (uri: string) => void;
  onCardButton: (card: CardModel, label: string) => void;
};

// Екі сұрақтың арасы: сұрақ экранның басында тұрғанда алдыңғы жауаптың соңы жоғарғы түймелердің астынан шығып тұрмайды.
const TURN_GAP = 56;

/** Соңғы сұрақтың чаттағы орны: сырғыту осыған қарайды (src/chat/useTurnScroll.ts). */
export type TurnLayout = {
  onTurn: (id: string, y: number) => void;
  onHead: (id: string, height: number) => void;
  onEnd: (id: string, y: number) => void;
};

type Props = {
  turns: Turn[]; busy?: string; actions: ThreadActions; layout: TurnLayout;
  room: number;       // соңғы сұрақ пен жауабына кемінде осынша биіктік беріледі: сұрақ экранның басына көтеріле алады
  flying?: string;    // ұшып бара жатқан хабарлама: орны бар, өзі әлі көрінбейді
  held?: string;      // мәзірі ашық хабарлама
  later: number;      // жаңа сұрақтың белгісі мен жауабы көпіршік қонған соң шығады, мс
};

export function ChatThread({ turns, busy, actions: a, layout, room, flying, held, later }: Props) {
  const seen = useRef(new Set(turns.flatMap((x) => x.items.map((m) => m.id)))).current;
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
  const answer = (m: Message) => {
    if (m.state?.kind === 'failed') return <FailedBlock onRetry={a.onRetry} />;
    if (m.state?.kind === 'error') return <ErrorCard onRetry={a.onRetry} onReport={a.onReport} />;
    if (m.state?.kind === 'nodb') return <NotInDb query={m.state.q ?? ''} onScan={a.onScan} />;
    if (m.places) return <PlacesResult d={m.places} onRadius={(i) => a.onRadius(m, i)} onOpen={(i) => a.onOpenMap(m, i)} />;
    const acts = cardActions(m);
    // Осы отырыста жазылып жатқан жауап әріптеп шығады; карточкалар мен түймелер мәтін біткен соң.
    if (m.streaming) typing.add(m.id);
    const live = typing.has(m.id) && !typed[m.id];
    return (
      <View style={{ gap: 14 }}>
        {m.html || m.text ? <View style={{ paddingHorizontal: INSET }}>{m.html ? (live
          ? <StreamingText html={m.html} live={!!m.streaming} onDone={() => setTyped((v) => ({ ...v, [m.id]: true }))} />
          : <RichText html={m.html} />)
          : <AssistantText text={m.text} />}</View> : null}
        {m.card && !(live && m.html && !m.streaming) ? <AnswerCard m={m.card} a={acts} /> : null}
        {m.choices ? <Choices items={m.choices} onPick={a.onPick} onNearest={() => a.onNearest(m)} /> : null}
        {m.links ? <View style={{ paddingHorizontal: INSET }}><Links links={m.links} /></View> : null}
        {m.cities ? (
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {CITIES.slice(0, 5).map((city) => <Chip key={city} label={city} onPress={() => a.onCity(city)} />)}
            <Chip label={t('place.otherCity')} onPress={() => a.onTypeCity(m.question)} />
          </View>
        ) : null}
        {m.ask ? <AskLocationCard title={t('place.askTitle')} desc={t('place.askDesc')} share={t('place.share')} city={t('place.city')} onShare={() => a.onShareLocation(m.question)} onCity={() => a.onTypeCity(m.question)} /> : null}
        {!m.card && !m.ask && !m.streaming && !(live && m.html) && (m.text || m.html) ? <View style={{ paddingHorizontal: INSET }}><Actions a={acts} /></View> : null}
      </View>
    );
  };
  return (
    <View style={{ gap: TURN_GAP }}>
      {turns.map((turn, i) => {
        const last = i === turns.length - 1;
        // Орны соңғы сұраққа ғана керек. key өзгермейді: жаңа сұрақ келгенде ескілері қайта салынбайды.
        const at = (f: (id: string, v: number) => void, k: 'y' | 'height') => (last ? (e: LayoutChangeEvent) => f(turn.id, e.nativeEvent.layout[k]) : undefined);
        return (
          <View key={turn.id} onLayout={at(layout.onTurn, 'y')} style={{ gap: 16, minHeight: last ? room : undefined }}>
            {turn.items.map((m, k) => {
              const mine = m.role === 'user';
              const fresh = !seen.has(m.id) && flying !== m.id;
              return (
                <Animated.View key={m.id} entering={fresh ? FadeIn.delay(mine ? 0 : later).duration(QUICK) : undefined} onLayout={k === 0 ? at(layout.onHead, 'height') : undefined}>
                  {mine ? <UserBubble m={m} flying={flying === m.id} held={held === m.id} onHold={a.onHold} onPhoto={a.onPhoto} /> : answer(m)}
                </Animated.View>
              );
            })}
            {last && busy ? <Animated.View key="busy" entering={FadeIn.delay(later).duration(QUICK)} style={{ paddingHorizontal: INSET }}><Busy label={busy} /></Animated.View> : null}
            <View onLayout={at(layout.onEnd, 'y')} style={{ marginTop: -16 }} />
          </View>
        );
      })}
    </View>
  );
}
