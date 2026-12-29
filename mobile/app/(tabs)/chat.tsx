import React, { ComponentRef, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, AppState, BackHandler, Keyboard, Pressable, Share, Text, TextInput, useWindowDimensions, View } from 'react-native';
import { router, useFocusEffect, useIsFocused } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import Animated, { useReducedMotion } from 'react-native-reanimated';
import { SHADOW } from '../../src/theme/shadow';
import { useHue } from '../../src/theme/hue';
import { Snow, useFinger } from '../../src/snow/Snow';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardHeight } from '../../src/theme/useKeyboardHeight';
import { useTabSpace } from '../../src/components/TabBar';
import { type } from '../../src/theme/type';
import { dimmed, fromAbove, fromBelow, hide, show } from '../../src/theme/motion';
import { MenuButton } from '../../src/components/MenuButton';
import { ChatEmpty } from '../../src/components/ChatEmpty';
import { PhotoViewer } from '../../src/components/PhotoViewer';
import { BarFade, GLASS, InputBar, overflows, textAt } from '../../src/components/InputBar';
import { Icon } from '../../src/components/Icon';
import { BUBBLE, ChatThread, Spot, ThreadActions } from '../../src/components/ChatThread';
import { ContextMenu, Dim, EditStrip, MenuAction, OWN_MENU_H, OwnMenu, PhotoStrip, PlusAction, PlusMenu, ReportSheet } from '../../src/menu/MenuParts';
import { dimStore } from '../../src/menu/dimStore';
import { overlayStore } from '../../src/menu/overlayStore';
import { shareStore } from '../../src/share/shareStore';
import { savedStore } from '../../src/saved/savedStore';
import { placesStore } from '../../src/places/store';
import { chatStore, uid, useChats } from '../../src/chat/store';
import { Drawer } from '../../src/chat/Drawer';
import { SlideOver } from '../../src/components/FadeIn';
import { HistoryView } from '../../src/chat/HistoryView';
import { FLIGHT, Launch, SendFlight } from '../../src/chat/SendFlight';
import { toTurns } from '../../src/chat/turns';
import { TAIL, overlong, useTurnScroll } from '../../src/chat/useTurnScroll';
import { nearestFirst, ask, choose, Photo, radius, retry, sendLocation, shareLocation, stop } from '../../src/chat/send';
import { openRoute } from '../../src/places/actions';
import type { Message } from '../../src/chat/types';
import { prefsStore, usePrefs } from '../../src/prefs';
import { CITIES } from '../../src/places/cities';
import { OptionSheet } from '../../src/components/OptionSheet';
import { useVoice } from '../../src/voice/useVoice';
import { t } from '../../src/i18n';

const plain = (html: string) => html.replace(/<br\s*\/?>|<\/(p|li|h\d|tr|blockquote)>/gi, '\n').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').trim();
const asText = (m: Message) => (m.text || (m.html ? plain(m.html) : '') || (m.card ? [m.card.title, m.card.bannerTitle, m.card.bannerSub, m.card.advice].filter(Boolean).join('\n') : ''));

const MAX_FILE_BYTES = 10 * 1024 * 1024;
async function fileSize(uri: string): Promise<number> {
  try { return new File(uri).size ?? 0; } catch { return 0; }
}

async function readBase64(uri: string): Promise<string | undefined> {
  try { return await new File(uri).base64(); } catch { return undefined; }
}

const HEADER = 56;

// Қарды қосып-өшіреді (Патша, 2026-12-29): қосулы тұрғанда көк, өшкенде сызықты.
function SnowButton({ on, onPress }: { on: boolean; onPress: () => void }) {
  const { c } = useTheme();
  return (
    <Pressable onPress={onPress} accessibilityRole="switch" accessibilityState={{ checked: on }} accessibilityLabel={t(on ? 'chat.snowOff' : 'chat.snowOn')}
      style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}>
      <Icon name={on ? 'snow' : 'snowoff'} color={on ? c.blue : c.textTertiary} size={20} />
    </Pressable>
  );
}

// Басып тұрғанда «Жаңа чат» атауы көрінеді, қолды жібергенде ашылады.
function NewChatButton({ onPress }: { onPress: () => void }) {
  const { c } = useTheme();
  const hue = useHue();
  const [hint, setHint] = useState(false);
  const held = useRef(false);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      {hint ? (
        <Animated.View entering={show} style={{ paddingHorizontal: 14, height: 32, borderRadius: 16, backgroundColor: c.textPrimary, justifyContent: 'center' }}>
          <Text style={{ ...type.labelStrong, fontSize: 13, color: c.bgBase }}>{t('hist.new')}</Text>
        </Animated.View>
      ) : null}
      <Pressable
        onPress={() => { if (!held.current) onPress(); }}
        onPressIn={() => { held.current = false; }}
        onLongPress={() => { held.current = true; setHint(true); }}
        onPressOut={() => { setHint(false); if (held.current) onPress(); }}
        delayLongPress={300}
        accessibilityRole="button" accessibilityLabel={t('hist.new')}
        style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center', opacity: dimmed(pressed) })}>
        <Icon name="newchat" color={hue('newchat', c.iconMenu)} size={21} />
      </Pressable>
    </View>
  );
}

const NO_MESSAGES: Message[] = [];

/** Мәзір хабарламаның астында ашылады; орын жетпесе, үстінде. */
function ownTop(at: Spot, head: number, floor: number): number {
  if (at.bottom + 6 + OWN_MENU_H <= floor - 6) return Math.max(head, at.bottom + 6);
  if (at.top - 6 - OWN_MENU_H >= head) return at.top - 6 - OWN_MENU_H;
  return floor - 6 - OWN_MENU_H;
}

export default function ChatScreen() {
  const { c, scheme } = useTheme();
  const top = useTopInset();
  const kb = useKeyboardHeight();
  const space = useTabSpace();
  const still = useReducedMotion();
  const { width, fontScale } = useWindowDimensions();
  const snowing = usePrefs().snow ?? !still;
  const { finger, touch, scroll: trail } = useFinger();
  const focused = useIsFocused();
  const [awake, setAwake] = useState(true);
  useEffect(() => { const sub = AppState.addEventListener('change', (s) => setAwake(s !== 'background')); return () => sub.remove(); }, []);
  const { chats, currentId, view, busy, opened } = useChats();
  const chat = chats.find((x) => x.id === currentId) ?? null;
  const id = chat?.id ?? '';
  const loading = chat ? busy[chat.id] : undefined;
  const turns = useMemo(() => toTurns(chat?.messages ?? NO_MESSAGES), [chat?.messages]);
  const [text, setText] = useState('');
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [plus, setPlus] = useState(false);
  const [covered, setCovered] = useState(false); // тарих беті чатты толық жауып тұр
  const [menu, setMenu] = useState<{ y: number; m: Message } | null>(null);
  const [own, setOwn] = useState<{ m: Message; at: Spot } | null>(null);          // өз хабарламасын басып тұрғандағы мәзір
  const [edit, setEdit] = useState<{ chat: string; id: string; more: boolean; back: string } | null>(null);
  const [sheet, setSheet] = useState(false);
  const [cityFor, setCityFor] = useState<string | null>(null); // қала таңдау: қайта жіберілетін сұрақ
  const [inputH, setInputH] = useState(66);
  const [zoom, setZoom] = useState<string | null>(null); // толық экранда ашылған сурет
  const [restH, setRestH] = useState(66);   // бос жазу жолағының биіктігі
  const [bar, setBar] = useState({ y: 4, h: 56 });
  const [areaH, setAreaH] = useState(0);
  const [launch, setLaunch] = useState<Launch | null>(null);
  const [shed, setShed] = useState({ key: 0, h: 0 });
  const input = useRef<ComponentRef<typeof TextInput>>(null);
  const sentAt = useRef(0);
  const voice = useVoice(setText, () => Alert.alert(t('chat.noVoice')));

  const empty = !chat || (chat.messages.length === 0 && !loading);
  const pad = kb ? kb + 8 : space + 4;
  const head = top + HEADER;
  const room = Math.max(0, areaH - space - 4 - restH - head - TAIL);
  const scroll = useTurnScroll({
    chatId: id, turn: turns[turns.length - 1], busy: !!loading, opened, head, room, under: inputH,
    wait: () => Math.max(0, FLIGHT.start - (Date.now() - sentAt.current)),
  });
  // Қар жазу жолағының дәл үстіне жиналады: жолақ пернетақтамен не мәтінмен көтерілсе, қар да бірге көтеріледі.
  const snowEnv = useMemo(() => ({ w: width, h: areaH, floor: areaH - pad - inputH + bar.y, left: 16, right: width - 16, round: overflows(text, width, fontScale) ? 24 : 28, dim: empty ? 0.9 : 0.6 }),
    [width, areaH, pad, inputH, bar.y, text, fontScale, empty]);
  // Басқа чатқа өткенде өзгерту күйі мен мәзір жабылады.
  if (edit && edit.chat !== id) { setEdit(null); setText(edit.back); setPhoto(null); }
  if (own && !chat?.messages.some((m) => m.id === own.m.id)) setOwn(null);

  useEffect(() => { dimStore.set(!!menu || sheet); return () => dimStore.set(false); }, [menu, sheet]);
  useEffect(() => {
    if (!sheet) return;
    overlayStore.set(<ReportSheet onCancel={() => setSheet(false)} onSubmit={() => setSheet(false)} />);
    return () => overlayStore.set(null);
  }, [sheet]);
  // Чат көрініп тұрғанда ғана: әйтпесе үстінен ашылған беттің «артқа» батырмасын ұстап қалады.
  useFocusEffect(useCallback(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (chatStore.get().view !== 'history') return false;
      chatStore.setView('chat');
      return true;
    });
    return () => sub.remove();
  }, []));

  // at — экрандағы басылған ұсыныстың орны: көпіршік жазу жолағынан емес, сол жерден ұшады.
  const send = (value?: string, at?: { x: number; y: number }) => {
    const q = (value ?? text).trim();
    const pic = at ? null : photo; // ұсыныс өзі ғана жіберіледі: жазылып тұрған мәтін мен сурет орнында қалады
    if ((!q && !pic) || loading) return;
    voice.cancel();
    const mid = uid();
    sentAt.current = Date.now();
    // Жазылған сұрақ жазу жолағынан, ұсыныс басылған жерінен орнына ұшады.
    if ((value === undefined || at) && q && !still) {
      const y = areaH - pad - inputH + bar.y;
      const above = pic ? BUBBLE.photo + BUBBLE.gap : 0;
      const from = textAt(overflows(text, width, fontScale));
      const start = at ? { x: at.x - BUBBLE.padX, y: at.y - BUBBLE.padY } : { x: 16 + from.x - BUBBLE.padX, y: y + from.y - BUBBLE.padY - 10 };
      setLaunch({ id: mid, text: q, ...start, land: (h) => head + above - overlong(h + above, room) });
      if (!at) setShed((v) => ({ key: v.key + 1, h: Math.max(0, bar.h - (restH - 10)) }));
    }
    if (!at) { setText(''); setPhoto(null); setEdit(null); }
    setPlus(false);
    ask(q, pic ?? undefined, { id: mid, replace: at ? undefined : edit?.id });
  };
  const land = () => setLaunch(null);
  const openPhoto = (uri: string) => { Keyboard.dismiss(); setPlus(false); setZoom(uri); };

  const startEdit = async (m: Message) => {
    if (loading) stop(id);
    const at = chat?.messages.findIndex((x) => x.id === m.id) ?? -1;
    const more = !!chat?.messages.slice(at + 1).some((x) => x.role === 'user');
    setEdit({ chat: id, id: m.id, more, back: edit ? edit.back : text });
    setText(m.text);
    const uri = m.photos?.[0];
    setPhoto(uri ? { uri, base64: await readBase64(uri), mime: 'image/jpeg' } : null);
    input.current?.focus();
  };
  const cancelEdit = () => { if (edit) setText(edit.back); setPhoto(null); setEdit(null); };

  const onPlusPick = async (a: PlusAction) => {
    setPlus(false);
    if (a === 'loc') {
      if (loading) return;
      const q = text.trim();
      setText('');
      sendLocation(q);
      return;
    }
    try {
      let asset: { uri: string; base64?: string | null; mimeType?: string | null } | undefined;
      if (a === 'cam') {
        if (!(await ImagePicker.requestCameraPermissionsAsync()).granted) return;
        const r = await ImagePicker.launchCameraAsync({ quality: 0.4, base64: true });
        if (!r.canceled) asset = r.assets[0];
      } else if (a === 'gal') {
        const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.4, base64: true });
        if (!r.canceled) asset = r.assets[0];
      } else {
        const r = await DocumentPicker.getDocumentAsync({ type: 'image/*', copyToCacheDirectory: true });
        if (!r.canceled) asset = r.assets[0];
      }
      if (asset && (await fileSize(asset.uri)) > MAX_FILE_BYTES) { Alert.alert(t('plus.tooBig')); return; }
      if (asset) setPhoto({ uri: asset.uri, base64: asset.base64 ?? (await readBase64(asset.uri)), mime: asset.mimeType ?? 'image/jpeg' });
    } catch { /* таңдау тоқтатылды */ }
  };

  const openShare = (m: Message) => {
    if (m.card?.share) { shareStore.set(m.card.share); router.push('/share'); }
    else Share.share({ message: asText(m) }).catch(() => {});
  };
  const save = (m: Message) => {
    const cm = m.card;
    if (cm) savedStore.add({ key: `${cm.title}|${cm.subtitle}`, group: 'product', title: cm.title, sub: cm.subtitle, badge: cm.bannerTitle, tone: cm.tone, kind: cm.kind });
  };
  const actions: ThreadActions = {
    onShareLocation: (q) => shareLocation(id, q),
    onCity: (city) => { prefsStore.set({ city }); ask(city); },
    onTypeCity: (q) => setCityFor(q ?? ''),
    onRadius: (m, i) => { radius(id, m, i); },
    onOpenMap: (m, i) => {
      const p = m.places;
      const query = p?.brand ?? '';
      const category = p?.brand ? 'all' : p?.kind === 'eat' ? 'restaurant' : p?.kind === 'shop' ? 'store' : 'all';
      if (m.placeDetails) placesStore.set(m.placeDetails, i ?? 0, { query, category, at: i === undefined && p?.me && p.km ? { ...p.me, delta: (p.km * 2.4) / 111 } : undefined });
      router.navigate('/places');
    },
    onRetry: () => retry(id),
    onPick: (i) => choose(id, i),
    onScan: () => router.navigate('/scanner'),
    onReport: () => setSheet(true),
    onFeedback: () => {},
    onCopy: (m) => { Clipboard.setStringAsync(asText(m)); },
    onShare: openShare,
    onMore: (m, y) => { Keyboard.dismiss(); setMenu({ y, m }); },
    onPhoto: openPhoto,
    onHold: (m, at) => { setPlus(false); setOwn({ m, at }); },
    onCardButton: (card) => {
      if (card.place) openRoute(card.place).then((ok) => { if (!ok) Alert.alert(t('place.routeFail')); });
      else ask(t('card.aboutAsk', { c: card.title }));
    },
    onNearest: async (m) => { if (!(await nearestFirst(id, m))) Alert.alert(t('place.noLoc')); },
  };
  const onMenuPick = (a: MenuAction) => {
    const m = menu?.m;
    setMenu(null);
    if (!m) return;
    if (a === 'report') setSheet(true);
    else if (a === 'share') openShare(m);
    else if (a === 'copy') Clipboard.setStringAsync(asText(m));
    else if (a === 'save') save(m);
  };

  return (
    <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: c.bgBase, paddingBottom: pad }} onLayout={(e) => setAreaH(e.nativeEvent.layout.height)} {...(snowing ? touch : null)}>
      <Animated.ScrollView
        ref={scroll.ref}
        // Тарих беті толық жапқанда чаттың өзі де жасырылады: Патшаның телефонында мәртебе белгілері оның үстіне шығып кеткен (2026-12-29).
        style={{ position: 'absolute', left: 0, right: 0, top: 0, bottom: pad, opacity: covered ? 0 : 1 }}
        showsVerticalScrollIndicator={false}
        scrollEventThrottle={16}
        onScroll={(e) => { scroll.onScroll(e); trail.move(e.nativeEvent.contentOffset.y); }}
        onScrollEndDrag={trail.end}
        onLayout={scroll.onView}
        onScrollBeginDrag={(e) => { scroll.stop(); land(); trail.begin(e.nativeEvent.contentOffset.y); }}
        contentContainerStyle={empty ? { flexGrow: 1, alignItems: 'stretch', justifyContent: 'center', paddingHorizontal: 16, paddingTop: head, paddingBottom: inputH } : { paddingHorizontal: BUBBLE.edge, paddingTop: head, paddingBottom: TAIL + inputH, opacity: scroll.hidden ? 0 : 1 }}
        keyboardShouldPersistTaps="handled"
      >
        {empty
          ? <ChatEmpty compact={!!kb} onPick={send} />
          : <ChatThread key={id} turns={turns} busy={loading} actions={actions} layout={scroll.layout} room={scroll.room} flying={launch?.id} held={own?.m.id} later={launch ? 380 : 0} />}
      </Animated.ScrollView>

      {/* Жоғарғы түймелер мәтіннің үстінде қалқып тұрады: чат бүкіл биіктікті алады. */}
      <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, top: 0, height: top, backgroundColor: c.bgBase }} />
      <View pointerEvents="box-none" style={{ position: 'absolute', left: 0, right: 0, top: top + 6, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', opacity: covered ? 0 : 1 }}>
        <MenuButton onPress={() => { Keyboard.dismiss(); overlayStore.set(<Drawer />); }} />
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <SnowButton on={snowing} onPress={() => prefsStore.set({ snow: !snowing })} />
          {!empty ? <NewChatButton onPress={() => { setText(''); setPhoto(null); chatStore.newChat(); }} /> : null}
        </View>
      </View>

      {!empty && !covered ? <BarFade height={inputH} bottom={pad} /> : null}
      <View collapsable={false} onLayout={(e) => { const h = e.nativeEvent.layout.height; setInputH(h); if (!text && !photo && !edit) setRestH(h); }} style={{ paddingHorizontal: 16, paddingTop: 4, paddingBottom: 6, gap: 6, opacity: covered ? 0 : 1 }}>
        {edit ? <EditStrip more={edit.more} onCancel={cancelEdit} /> : null}
        {photo ? <PhotoStrip uris={[photo.uri]} onRemove={() => setPhoto(null)} onOpen={openPhoto} /> : null}
        <View onLayout={(e) => { const { y, height } = e.nativeEvent.layout; setBar({ y, h: height }); }}>
        <InputBar
          inputRef={input} shed={shed}
          value={text} onChangeText={setText} hasAttachment={!!photo} busy={!!loading} listening={voice.listening} level={voice.level}
          placeholder={voice.listening ? t('chat.listening') : t('chat.placeholder')}
          plusOpen={plus} onPlus={() => setPlus((v) => !v)} onSend={() => send()} onStop={() => stop(id)} onMic={voice.toggle}
        />
        </View>
      </View>

      {snowing && areaH > 0 && !covered ? <Snow env={snowEnv} finger={finger} run={focused && awake} /> : null}
      {/* Жазып отырғанда жиналған қарға тисе, пернетақта жабылмайды: бұл жолақ басуды чаттың мәтініне жеткізбейді, саусақты қар ғана көреді. */}
      {snowing && kb && !covered ? <View onStartShouldSetResponder={() => true} style={{ position: 'absolute', left: 16, right: 16, top: snowEnv.floor - 32, height: 36 }} /> : null}

      {launch ? <SendFlight key={launch.id} launch={launch} onLand={land} /> : null}

      {scroll.away && !empty ? (
        <Animated.View entering={show} exiting={hide} style={{ position: 'absolute', alignSelf: 'center', bottom: pad + inputH + 8 }}>
          <Pressable onPress={scroll.toEnd} accessibilityRole="button" accessibilityLabel="down"
            style={({ pressed }) => ({ width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: pressed ? c.bgSurface2 : `${scheme === 'dark' ? c.bgSurface : c.bgBase}${GLASS}`, boxShadow: SHADOW.lift })}>
            <Icon name="arrowdown" color={c.textPrimary} size={18} />
          </Pressable>
        </Animated.View>
      ) : null}

      {plus ? (
        <>
          <Pressable onPress={() => setPlus(false)} style={{ position: 'absolute', inset: 0, bottom: pad + inputH }} />
          <Animated.View entering={fromBelow} exiting={hide} style={{ position: 'absolute', left: 16, bottom: pad + inputH }}>
            <PlusMenu onPick={onPlusPick} />
          </Animated.View>
        </>
      ) : null}
      {own ? (
        <>
          <Pressable onPress={() => setOwn(null)} accessibilityLabel="close" style={{ position: 'absolute', inset: 0 }} />
          <Animated.View entering={fromAbove} exiting={hide} style={{ position: 'absolute', right: BUBBLE.edge, top: ownTop(own.at, head, areaH - pad - inputH) }}>
            <OwnMenu canEdit={!!own.m.text && !own.m.text.startsWith('📍')} onCopy={() => { Clipboard.setStringAsync(own.m.text); }} onEdit={() => startEdit(own.m)} onClose={() => setOwn(null)} />
          </Animated.View>
        </>
      ) : null}
      <PhotoViewer uri={zoom} onClose={() => setZoom(null)} />
      <OptionSheet visible={cityFor !== null} title={t('chat.city')} options={CITIES.map((x) => ({ value: x, label: x }))}
        onClose={() => setCityFor(null)}
        onPick={(city) => { prefsStore.set({ city }); ask(cityFor || city, undefined, { city, silent: !!cityFor }); }} />
      {menu ? (
        <>
          <Animated.View entering={show} exiting={hide} style={{ position: 'absolute', inset: 0 }}><Dim onPress={() => setMenu(null)} /></Animated.View>
          <Animated.View entering={fromAbove} exiting={hide} style={{ position: 'absolute', right: 20, top: Math.max(top + 40, Math.min(menu.y - 260, areaH - 300)) }}>
            <ContextMenu onPick={onMenuPick} />
          </Animated.View>
        </>
      ) : null}

      <SlideOver open={view === 'history'} onCovered={setCovered} style={{ position: 'absolute', inset: 0, backgroundColor: c.bgBase, paddingBottom: kb ? kb : space }}>
        <HistoryView top={top} />
      </SlideOver>
    </View>
  );
}
