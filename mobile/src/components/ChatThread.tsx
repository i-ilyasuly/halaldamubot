import React, { ComponentRef, useRef, useState } from 'react';
import { Image, LayoutChangeEvent, Linking, Pressable, Text, View } from 'react-native';
import { Appear } from './FadeIn';
import { useTheme } from '../theme/useTheme';
import { haptic } from '../theme/haptics';
import { type } from '../theme/type';
import { t } from '../i18n';
import { Actions, AnswerCard, CardActions, CardModel } from './AnswerCard';
import { Chip } from './Chip';
import { Thinking } from '../thinking/Thinking';
import { toCardModel } from './cardModel';
import { fmtDist } from '../places/mapPlaces';
import { FailedBlock, ErrorCard, NotInDb } from '../states/StateParts';
import { ListCard } from '../places/ListCard';
import { AskLocationCard, OutlineButton, PlacesResult } from '../places/PlacesParts';
import { branchParts, rowAddress, sameBrand } from '../places/address';
import { ProductList } from '../products/ProductList';
import { useHue } from '../theme/hue';
import { Icon } from './Icon';
import type { AgentItem, ApiProduct } from '../api/client';
import type { BusyState } from '../chat/store';
import type { Message } from '../chat/types';
import type { Turn } from '../chat/turns';
import { AlternativesStrip, FollowUpChips, IngredientXrayBar, VsComparisonCard } from '../chat/ChatWidgets';
import { extractInlineCardIds, extractInlineOrgIds, extractOrgInlineProductIds, RichChatContext, RichText, StreamingText } from '../chat/RichText';
import { DoubleTapLike, useSelectable } from '../chat/DoubleTapLike';
import { useTextSize } from '../chat/textSize';
import { CITIES } from '../places/cities';
import { VoiceBubble } from './VoiceBubble';

/** Жауап мәтіні экран шетінен 24 dp, карточкалар мен кесте 16 dp (Gemini скриншотындағыдай). */
const INSET = 8;

// Жіберу қимылындағы көпіршік пен чаттағысы дәл бірдей болуы керек: өлшемдері осы жерде ғана.
export const BUBBLE = { edge: 16, radius: 20, padX: 14, padY: 8, photo: 120, gap: 6, max: (screen: number) => (screen - 32) * 0.82 } as const;

const PIN = '📍';

export function BubbleText({ text }: { text: string }) {
  const { c } = useTheme();
  const S = useTextSize();
  const hue = useHue();
  // «Менің орным» хабарламасы: белгісі смайлик емес, иконка.
  if (text.startsWith(PIN)) {
    return (
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: BUBBLE.padY, paddingHorizontal: BUBBLE.padX }}>
        <Icon name="pin" color={hue('pin', c.halalFg)} size={18} />
        <Text style={{ ...S.BUBBLE, color: c.textPrimary, flexShrink: 1 }}>{text.slice(PIN.length).trim()}</Text>
      </View>
    );
  }
  return <Text style={{ ...S.BUBBLE, color: c.textPrimary, paddingVertical: BUBBLE.padY, paddingHorizontal: BUBBLE.padX }}>{text}</Text>;
}

/** ЖИ аудиодан түсінген сөзді жауаптың басында көрсететін ықшам дәйексөз. */
function TranscriptHeader({ text }: { text: string }) {
  const { c } = useTheme();
  return (
    <View
      style={{
        marginHorizontal: INSET,
        paddingVertical: 8,
        paddingHorizontal: 12,
        borderRadius: 12,
        backgroundColor: c.bgSurface,
        borderLeftWidth: 3,
        borderLeftColor: c.brandPrimary,
        gap: 3,
      }}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
        <Icon name="ear" color={c.brandPrimary} size={14} />
        <Text style={{ ...type.micro, fontWeight: '600', color: c.textSecondary }}>{t('chat.heard')}</Text>
      </View>
      <Text style={{ ...type.body, color: c.textPrimary }}>«{text}»</Text>
    </View>
  );
}

/** Басып тұрған көпіршіктің экрандағы орны. */
export type Spot = { top: number; bottom: number };

export function UserBubble({ m, flying, held, onHold, onPhoto, onPick }: { m: Message; flying?: boolean; held?: boolean; onHold: (m: Message, at: Spot) => void; onPhoto: (uri: string) => void; onPick?: (i: AgentItem) => void }) {
  const { c } = useTheme();
  const ref = useRef<ComponentRef<typeof View>>(null);
  const hold = () => ref.current?.measureInWindow((_x, y, _w, h) => onHold(m, { top: y, bottom: y + h }));
  if (m.pickedOrg) {
    const it = m.pickedOrg;
    const kind = toCardModel(it).kind ?? 'none';
    const sub = [it.distance_m === undefined ? '' : fmtDist(it.distance_m, it.approx), rowAddress(it.address || it.region)].filter(Boolean).join(' · ');
    return (
      <View style={{ alignItems: 'flex-end' }}>
        <View
          ref={ref}
          style={{
            width: '88%',
            borderRadius: 20,
            padding: 3,
            backgroundColor: held ? c.bubbleHeld : c.bubbleUser,
            opacity: flying ? 0 : 1,
          }}
        >
          <ListCard
            onPress={() => onPick?.(it)}
            item={{
              title: it.title,
              sub,
              kind,
              place: {
                image: it.image_url || undefined,
                until: it.date_end && kind !== 'stopped' ? t('place.until', { d: it.date_end }) : undefined,
              },
            }}
          />
        </View>
      </View>
    );
  }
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
      {m.audio ? (
        <View ref={m.text ? undefined : ref} style={{ opacity: flying ? 0 : 1 }}>
          <VoiceBubble audio={m.audio} held={held} onLongPress={hold} />
        </View>
      ) : null}
      {m.text ? (
        <Pressable ref={ref} onLongPress={hold} delayLongPress={350} accessibilityHint={t('own.hint')}
          style={{ maxWidth: '82%', backgroundColor: held ? c.bubbleHeld : c.bubbleUser, borderRadius: BUBBLE.radius, opacity: flying ? 0 : 1 }}>
          <BubbleText text={m.text} />
        </Pressable>
      ) : null}
    </View>
  );
}

export function AssistantText({ text }: { text: string }) {
  const { c } = useTheme();
  const S = useTextSize();
  const selectable = useSelectable();
  return <Text selectable={selectable} selectionColor={c.select} style={{ ...S.LINE, color: c.textPrimary }}>{text}</Text>;
}

const FIRST = 6; // одан көбі «Тағы N» арқылы ашылады

// Бірнеше нәтиже: басқанда толық карточка ашылады. Әрқайсысында бренд аты мен суреті, астында мекенжайы (Патша, 2026-12-28).
function Choices({ items, onPick, onNearest }: { items: AgentItem[]; onPick: (i: AgentItem) => void; onNearest: () => Promise<void> }) {
  const { c } = useTheme();
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const branches = sameBrand(items);
  const shown = all ? items : items.slice(0, items.length <= FIRST + 1 ? items.length : FIRST);
  const placed = items.filter((it) => it.kind === 'company' && typeof it.lat === 'number').length;
  const sorted = items.some((it) => it.distance_m !== undefined);
  return (
    <View style={{ gap: 8 }}>
      {shown.map((it, i) => {
        const kind = toCardModel(it).kind ?? 'none';
        const num = items.length > 1 ? i + 1 : undefined;
        if (it.kind !== 'company') return <ListCard key={`${it.id}-${i}`} n={num} item={{ title: it.title, sub: it.name, kind }} onPress={() => onPick(it)} />;
        const at = branches ? branchParts(it.address || it.region).name : '';
        const sub = [it.distance_m === undefined ? '' : fmtDist(it.distance_m, it.approx), rowAddress(it.address || it.region), at].filter(Boolean).join(' · ');
        return <ListCard key={`${it.id}-${i}`} n={num} onPress={() => onPick(it)}
          item={{ title: it.title, sub, kind, place: { image: it.image_url || undefined, until: it.date_end && kind !== 'stopped' ? t('place.until', { d: it.date_end }) : undefined } }} />;
      })}
      {shown.length < items.length ? <OutlineButton small label={t('place.more', { n: items.length - shown.length })} onPress={() => setAll(true)} /> : null}
      {placed > 1 && !sorted ? (
        <Pressable disabled={busy} onPress={() => { setBusy(true); onNearest().finally(() => setBusy(false)); }} accessibilityRole="button"
          style={({ pressed }) => ({ height: 36, borderRadius: 999, flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', backgroundColor: c.brandSoft, opacity: busy || pressed ? 0.6 : 1 })}>
          <Icon name="locate" color={c.brandSoftFg} size={16} />
          <Text style={{ ...type.bodyStrong, color: c.brandSoftFg }}>{t('place.toMe')}</Text>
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

function Busy({ status }: { status: BusyState }) {
  return <Thinking label={status.label} icon={status.icon} history={status.history} />;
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
  onReport: (m?: Message) => void;
  onFeedback: (m: Message, v: 'up' | 'down') => void;
  onCopy: (m: Message) => void;
  onShare: (m: Message) => void;
  onMore: (m: Message, y: number) => void;
  onHold: (m: Message, at: Spot) => void;
  onPhoto: (uri: string) => void;
  onOpenOrg?: (orgKey: string, orgTitle: string, city?: string) => void;
  onPickInlineOrg?: (it: Extract<AgentItem, { kind: 'company' }>) => void;
  onSelectProduct?: (p: ApiProduct) => void;
  onSuggest?: (q: string) => void;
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
  turns: Turn[]; busy?: BusyState; actions: ThreadActions; layout: TurnLayout;
  room: number;       // соңғы сұрақ пен жауабына кемінде осынша биіктік беріледі: сұрақ экранның басына көтеріле алады
  flying?: string;    // ұшып бара жатқан хабарлама: орны бар, өзі әлі көрінбейді
  held?: string;      // мәзірі ашық хабарлама
  later: number;      // жаңа сұрақтың белгісі мен жауабы көпіршік қонған соң шығады, мс
};

export function ChatThread({ turns, busy, actions: a, layout, room, flying, held, later }: Props) {
  const seen = useRef(new Set(turns.flatMap((x) => x.items.map((m) => m.id)))).current;
  const typing = useRef(new Set<string>()).current;
  const [typed, setTyped] = useState<Record<string, boolean>>({});
  const cardActions = (m: Message): CardActions => ({
    onMore: (y) => a.onMore(m, y),
    onCopy: () => a.onCopy(m),
    onShare: () => a.onShare(m),
    onUp: () => { a.onFeedback(m, 'up'); },
    onDown: () => { a.onFeedback(m, 'down'); },
    onButton: (label) => m.card && a.onCardButton(m.card, label),
    picked: m.feedback,
  });
  const answer = (m: Message) => {
    if (m.state?.kind === 'failed') return <FailedBlock onRetry={a.onRetry} />;
    if (m.state?.kind === 'error') return <ErrorCard onRetry={a.onRetry} onReport={() => a.onReport(m)} />;
    if (m.state?.kind === 'nodb') return <NotInDb query={m.state.q ?? ''} onScan={a.onScan} />;
    if (m.places) return <PlacesResult d={m.places} details={m.placeDetails} onRadius={(i) => a.onRadius(m, i)} onOpen={(i) => a.onOpenMap(m, i)} />;
    const acts = cardActions(m);
    // Осы отырыста жазылып жатқан жауап әріптеп шығады; карточкалар мен түймелер мәтін біткен соң.
    if (m.streaming) typing.add(m.id);
    const live = typing.has(m.id) && !typed[m.id];
    const doneTyping = !m.streaming && !(live && m.html);
    const cityChips = m.cityList?.length ? m.cityList.slice(0, 6) : CITIES.slice(0, 5);
    const canLike = !m.ask && doneTyping && !!(m.text || m.html);
    const inlineIds = extractInlineCardIds(m.html);
    const allItems = m.entities ?? m.choices;
    const inlineOrgIds = extractInlineOrgIds(m.html, allItems);
    const inlineOrgProdIds = extractOrgInlineProductIds(m.html, allItems, m.products);
    const topProducts = m.products?.length ? m.products.filter((p) => !inlineIds.has(p.id) && !inlineOrgProdIds.has(p.id)) : undefined;
    const topAlternatives = !topProducts?.length && !inlineOrgProdIds.size && m.alternatives?.length ? m.alternatives : undefined;
    const bottomAlternatives = (topProducts?.length || inlineOrgProdIds.size) && m.alternatives?.length ? m.alternatives : undefined;
    const bottomChoices = m.choices?.length ? m.choices.filter((it) => it.kind !== 'company' || !inlineOrgIds.has(it.id)) : undefined;
    return (
      <View style={{ gap: 14 }}>
        {m.transcript ? <TranscriptHeader text={m.transcript} /> : null}
        {topProducts?.length ? <ProductList items={topProducts} onPhoto={a.onPhoto} onOpenOrg={a.onOpenOrg} onSelectProduct={a.onSelectProduct} /> : null}
        {topAlternatives?.length ? <AlternativesStrip items={topAlternatives} onPhoto={a.onPhoto} onOpenOrg={a.onOpenOrg} onSelectProduct={a.onSelectProduct} /> : null}
        {m.html || m.text ? (
          <RichChatContext.Provider value={{ products: m.products, alternatives: m.alternatives, items: allItems, onPhoto: a.onPhoto, onOpenOrg: a.onOpenOrg, onPickItem: a.onPick, onPickInlineOrg: a.onPickInlineOrg, onSelectProduct: a.onSelectProduct }}>
            <DoubleTapLike enabled={canLike} liked={m.feedback === 'up'} onLike={() => a.onFeedback(m, 'up')} style={{ paddingHorizontal: INSET }}>
              {m.html ? (live
                ? <StreamingText html={m.html} live={!!m.streaming} onDone={() => setTyped((v) => ({ ...v, [m.id]: true }))} />
                : <RichText html={m.html} />)
                : <AssistantText text={m.text} />}
            </DoubleTapLike>
          </RichChatContext.Provider>
        ) : null}
        {m.comparison && doneTyping ? <VsComparisonCard comparison={m.comparison} onOpenOrg={a.onOpenOrg} /> : null}
        {m.xray?.length && doneTyping ? <IngredientXrayBar items={m.xray} /> : null}
        {m.card && doneTyping ? <AnswerCard m={m.card} a={acts} /> : null}
        {bottomChoices?.length && doneTyping ? <Choices items={bottomChoices} onPick={a.onPick} onNearest={() => a.onNearest(m)} /> : null}
        {m.links ? <View style={{ paddingHorizontal: INSET }}><Links links={m.links} /></View> : null}
        {m.cities ? (
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {cityChips.map((city) => <Chip key={city} label={city} onPress={() => { haptic.tick(); a.onCity(city); }} />)}
            <Chip label={t('place.otherCity')} onPress={() => { haptic.tick(); a.onTypeCity(m.question); }} />
          </View>
        ) : null}
        {m.ask ? <AskLocationCard title={t('place.askTitle')} desc={t('place.askDesc')} share={t('place.share')} city={t('place.city')} onShare={() => a.onShareLocation(m.question)} onCity={() => a.onTypeCity(m.question)} /> : null}
        {bottomAlternatives?.length && doneTyping ? <AlternativesStrip items={bottomAlternatives} onPhoto={a.onPhoto} onOpenOrg={a.onOpenOrg} onSelectProduct={a.onSelectProduct} /> : null}
        {!m.card && !m.ask && doneTyping && (m.text || m.html) ? <View style={{ paddingHorizontal: INSET }}><Actions a={acts} /></View> : null}
        {m.suggestions?.length && doneTyping && !m.cities && !m.ask ? <FollowUpChips suggestions={m.suggestions} onSuggest={a.onSuggest} /> : null}
      </View>
    );
  };
  return (
    <View style={{ gap: TURN_GAP }}>
      {turns.map((turn, i) => {
        const last = i === turns.length - 1;
        // Жауап мәтіні не карточкасы экранда көрініп басталған сәтте «Ойлануда…» лентасы бірден жоғалады.
        const hasVisibleAnswer = last && turn.items.some((m) => {
          if (m.role !== 'assistant') return false;
          const htmlText = m.html ? m.html.replace(/<[^>]+>/g, '').trim() : '';
          return !!(htmlText || m.text?.trim() || m.card || m.places || m.state);
        });
        const showBusy = last && !!busy && !hasVisibleAnswer;
        // Орны соңғы сұраққа ғана керек. key өзгермейді: жаңа сұрақ келгенде ескілері қайта салынбайды.
        const at = (f: (id: string, v: number) => void, k: 'y' | 'height') => (last ? (e: LayoutChangeEvent) => f(turn.id, e.nativeEvent.layout[k]) : undefined);
        const userMsgs = turn.items.filter((m) => m.role === 'user');
        const assistantMsgs = turn.items.filter((m) => m.role !== 'user');
        return (
          <View key={turn.id} onLayout={at(layout.onTurn, 'y')} style={{ gap: 16, minHeight: last ? room : undefined }}>
            {userMsgs.map((m, k) => {
              const fresh = !seen.has(m.id) && flying !== m.id;
              return (
                <Appear key={m.id} on={fresh} delay={0} onLayout={k === 0 ? at(layout.onHead, 'height') : undefined}>
                  <UserBubble m={m} flying={flying === m.id} held={held === m.id} onHold={a.onHold} onPhoto={a.onPhoto} onPick={a.onPick} />
                </Appear>
              );
            })}
            {showBusy ? <Appear key="busy" delay={later} style={{ paddingHorizontal: INSET }}><Busy status={busy!} /></Appear> : null}
            {assistantMsgs.map((m) => {
              const fresh = !seen.has(m.id) && flying !== m.id;
              return (
                <Appear key={m.id} on={fresh} delay={later}>
                  {answer(m)}
                </Appear>
              );
            })}
            <View onLayout={at(layout.onEnd, 'y')} style={{ marginTop: -16 }} />
          </View>
        );
      })}
    </View>
  );
}
