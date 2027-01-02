import React, { ComponentRef, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, AppState, BackHandler, Keyboard, Linking, Pressable, Share, Text, TextInput, useWindowDimensions, View } from 'react-native';
import { router, useFocusEffect, useIsFocused } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import Animated, { useReducedMotion } from 'react-native-reanimated';
import { SHADOW } from '../../src/theme/shadow';
import { Snow, useFinger } from '../../src/snow/Snow';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardHeight } from '../../src/theme/useKeyboardHeight';
import { useTabSpace } from '../../src/components/TabBar';
import { type } from '../../src/theme/type';
import { haptic } from '../../src/theme/haptics';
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
import { placePageStore } from '../../src/places/placePageStore';
import { chatStore, uid, useChats } from '../../src/chat/store';
import { Drawer } from '../../src/chat/Drawer';
import { SlideOver } from '../../src/components/FadeIn';
import { HistoryView } from '../../src/chat/HistoryView';
import { FLIGHT, Launch, SendFlight } from '../../src/chat/SendFlight';
import { toTurns } from '../../src/chat/turns';
import { TAIL, overlong, useTurnScroll } from '../../src/chat/useTurnScroll';
import { nearestFirst, ask, choose, Photo, radius, retry, sendLocation, shareLocation, stop } from '../../src/chat/send';
import { installId } from '../../src/chat/installId';
import { ApiProduct, sendFeedback } from '../../src/api/client';
import { authStore } from '../../src/auth/authStore';
import { openRoute } from '../../src/places/actions';
import { ProductDetailModal } from '../../src/places/detail/OrgTabsContent';
import type { Message } from '../../src/chat/types';
import { prefsStore, usePrefs } from '../../src/prefs';
import { CITIES } from '../../src/places/cities';
import { OptionSheet } from '../../src/components/OptionSheet';
import { useVoice } from '../../src/voice/useVoice';
import { getLang, t } from '../../src/i18n';

const ENT: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", '#39': "'", nbsp: ' ' };
const decodeEntities = (s: string) => s.replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (m, e: string) => {
  const low = e.toLowerCase();
  if (ENT[low] !== undefined) return ENT[low];
  if (e[0] === '#') {
    const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
    return n > 0 && n < 0x110000 ? String.fromCodePoint(n) : m;
  }
  return m;
});
const plain = (html: string) => decodeEntities(html.replace(/<br\s*\/?>|<cards\b[^>]*?\/?>|<\/(p|li|h\d|tr|blockquote)>/gi, '\n').replace(/<[^>]+>/g, '')).trim();
const asText = (m: Message) => (
  m.text
  || (m.html ? plain(m.html) : '')
  || (m.card ? [m.card.title, m.card.bannerTitle, m.card.bannerSub, m.card.advice].filter(Boolean).join('\n') : '')
  || (m.products?.length ? m.products.map((p) => `${p.name} (${p.org_title})`).join('\n') : '')
);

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
  const [hint, setHint] = useState(false);
  const held = useRef(false);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      {hint ? (
        <Animated.View entering={show} style={{ paddingHorizontal: 14, height: 32, borderRadius: 16, backgroundColor: c.brandSoft, justifyContent: 'center' }}>
          <Text style={{ ...type.footnoteStrong, color: c.brandSoftFg }}>{t('hist.new')}</Text>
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
        <Icon name="newchat" color={c.tabIconActive} size={21} />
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
  const [reportTarget, setReportTarget] = useState<Message | null | undefined>(undefined);
  const [toast, setToast] = useState<string | null>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [cityFor, setCityFor] = useState<string | null>(null); // қала таңдау: қайта жіберілетін сұрақ
  const [inputH, setInputH] = useState(66);
  const [zoom, setZoom] = useState<string | null>(null); // толық экранда ашылған сурет
  const [pickedProduct, setPickedProduct] = useState<ApiProduct | null>(null); // чаттағы тауар карточкасын басқанда ашылатын төменгі терезе
  const [restH, setRestH] = useState(66);   // бос жазу жолағының биіктігі
  const [bar, setBar] = useState({ y: 4, h: 56 });
  const [areaH, setAreaH] = useState(0);
  const [launch, setLaunch] = useState<Launch | null>(null);
  const [shed, setShed] = useState({ key: 0, h: 0 });
  const input = useRef<ComponentRef<typeof TextInput>>(null);
  const sentAt = useRef(0);
  const showToast = useCallback((label: string) => {
    if (toastTimer.current) clearTimeout(toastTimer.current);
    setToast(label);
    toastTimer.current = setTimeout(() => { setToast(null); toastTimer.current = null; }, 1800);
  }, []);
  useEffect(() => () => { if (toastTimer.current) clearTimeout(toastTimer.current); }, []);

  const voice = useVoice(
    useCallback(async (clip) => {
      const base64 = await readBase64(clip.uri);
      if (!base64) {
        Alert.alert(t('chat.noVoice'));
        return;
      }
      Keyboard.dismiss();
      setPlus(false);
      const pic = photo;
      const caption = text.trim();
      setText('');
      setPhoto(null);
      await ask(caption, pic ?? undefined, {
        source: 'voice',
        audio: {
          uri: clip.uri,
          base64,
          mime: clip.mime,
          durationMs: clip.durationMs,
          peaks: clip.peaks,
        },
      });
    }, [photo, text]),
    useCallback((reason, canAskAgain) => {
      if (reason === 'too_short') {
        showToast(t('chat.tooShort'));
        return;
      }
      if (reason === 'permission') {
        Alert.alert(
          t('chat.micDenied'),
          undefined,
          canAskAgain === false
            ? [
                { text: t('hist.cancel'), style: 'cancel' },
                { text: t('chat.openSettings'), onPress: () => { void Linking.openSettings(); } },
              ]
            : [{ text: 'OK' }],
        );
        return;
      }
      Alert.alert(t('chat.noVoice'));
    }, [showToast]),
  );

  // Басқа экранға өткенде жазылып жатқан аудионы тоқтатып, микрофонды босату.
  useEffect(() => {
    if (!focused && voice.recording) {
      void voice.cancel();
    }
  }, [focused, voice]);

  const questionFor = useCallback((m?: Message | null): string => {
    const msgs = chat?.messages ?? NO_MESSAGES;
    if (!m) return msgs.filter((x) => x.role === 'user').pop()?.text ?? '';
    const idx = msgs.findIndex((x) => x.id === m.id);
    const slice = idx >= 0 ? msgs.slice(0, idx) : msgs;
    return slice.filter((x) => x.role === 'user').pop()?.text ?? '';
  }, [chat?.messages]);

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

  // Басқа чатқа өткенде өзгерту күйі мен мәзір жабылады (сыртқы стор жазылымы арқылы).
  const activeEdit = edit && edit.chat === id ? edit : null;
  const activeOwn = own && chat?.messages.some((m) => m.id === own.m.id) ? own : null;
  const editRef = useRef(edit);
  useEffect(() => { editRef.current = edit; }, [edit]);
  useEffect(() => chatStore.subscribe(() => {
    const cur = chatStore.get().currentId ?? '';
    const ed = editRef.current;
    if (ed && ed.chat !== cur) {
      setEdit(null);
      setText(ed.back);
      setPhoto(null);
    }
  }), []);

  const sheetOpen = reportTarget !== undefined;
  useEffect(() => { dimStore.set(!!menu || sheetOpen); return () => dimStore.set(false); }, [menu, sheetOpen]);
  useEffect(() => {
    if (!sheetOpen) return;
    overlayStore.set(
      <ReportSheet
        onCancel={() => setReportTarget(undefined)}
        onSubmit={(reason, comment) => {
          const target = reportTarget;
          setReportTarget(undefined);
          showToast(t('rep.sent'));
          void (async () => {
            const [iid, token] = await Promise.all([installId(), authStore.getAccessToken().catch(() => null)]);
            await sendFeedback({
              kind: 'report',
              reason,
              comment,
              message_id: target?.id,
              question: questionFor(target),
              answer: target ? asText(target) : '',
              tools: target?.tools,
              lang: getLang() === 'ru' ? 'ru' : 'kz',
            }, iid, token);
          })();
        }}
      />,
    );
    return () => overlayStore.set(null);
  }, [sheetOpen, reportTarget, questionFor, showToast]);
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
    haptic.soft();
    void voice.cancel();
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
    const base64 = uri ? await readBase64(uri) : undefined;
    setPhoto(uri && base64 ? { uri, base64, mime: m.photoMime ?? 'image/jpeg' } : null);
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
        if (!(await ImagePicker.requestCameraPermissionsAsync()).granted) {
          Alert.alert(t('chat.noCamera'));
          return;
        }
        const r = await ImagePicker.launchCameraAsync({ quality: 0.75, base64: true });
        if (!r.canceled) asset = r.assets[0];
      } else if (a === 'gal') {
        const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.75, base64: true });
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
    if (cm) {
      haptic.soft();
      savedStore.add({ key: `${cm.title}|${cm.subtitle}`, group: 'product', title: cm.title, sub: cm.subtitle, badge: cm.bannerTitle, tone: cm.tone, kind: cm.kind });
      showToast(t('menu.saved'));
      return;
    }
    const prod = m.products?.[0];
    if (prod) {
      haptic.soft();
      const tone = prod.status === 'listed' || prod.status === 'restaurant' || prod.status === 'water' ? 'halal' : prod.status === 'pork' ? 'haram' : prod.status === 'expired' ? 'expired' : 'doubt';
      savedStore.add({ key: `prod|${prod.id}`, group: 'product', title: prod.name, sub: prod.org_title, badge: prod.until ? t('place.until', { d: prod.until }) : t('card.company'), tone });
      showToast(t('menu.saved'));
      return;
    }
    const body = asText(m);
    if (body) {
      haptic.soft();
      const q = questionFor(m) || body.slice(0, 60);
      savedStore.add({ key: `ans|${m.id}`, group: 'product', title: q.slice(0, 80), sub: body.slice(0, 140), badge: t('tab.chat'), tone: 'unknown' });
      showToast(t('menu.saved'));
    }
  };
  const handleFeedback = (m: Message, v: 'up' | 'down') => {
    if (v === 'up') haptic.soft();
    else haptic.tick();
    if (id) chatStore.patch(id, m.id, { feedback: v });
    void (async () => {
      const [iid, token] = await Promise.all([installId(), authStore.getAccessToken().catch(() => null)]);
      await sendFeedback({
        kind: v,
        message_id: m.id,
        question: questionFor(m),
        answer: asText(m),
        tools: m.tools,
        lang: getLang() === 'ru' ? 'ru' : 'kz',
      }, iid, token);
    })();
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
    onRetry: () => { void retry(id); },
    onPick: (i) => {
      if (i.kind === 'company') {
        haptic.tick();
        Keyboard.dismiss();
        const tone = i.status === 'revoked' ? 'haram' : i.status === 'expired' ? 'expired' : i.status === 'active' ? 'halal' : 'warn';
        const end = i.status === 'revoked' ? '' : i.date_end;
        placePageStore.open({
          id: i.id,
          title: i.title,
          subtitle: i.address || i.region || '',
          cert: end || '',
          tone,
          badge: '',
          address: i.address || i.region || undefined,
          image: i.image_url || undefined,
          until: end ? t('place.until', { d: end }) : undefined,
          lat: i.lat ?? undefined,
          lon: i.lon ?? undefined,
        });
        router.push({ pathname: '/place', params: { id: i.id, ...(i.region ? { city: i.region } : {}) } });
        return;
      }
      choose(id, i);
    },
    onScan: () => router.navigate('/scanner'),
    onReport: (m) => setReportTarget(m ?? null),
    onFeedback: handleFeedback,
    onCopy: (m) => { haptic.success(); Clipboard.setStringAsync(asText(m)); showToast(t('menu.copied')); },
    onShare: openShare,
    onMore: (m, y) => { Keyboard.dismiss(); setMenu({ y, m }); },
    onPhoto: openPhoto,
    onOpenOrg: (orgKey, orgTitle, city) => {
      Keyboard.dismiss();
      placePageStore.open({ id: orgKey, title: orgTitle || orgKey, subtitle: '', cert: '', tone: 'halal', badge: '' });
      router.push({ pathname: '/place', params: { id: orgKey, ...(city ? { city } : {}) } });
    },
    onPickInlineOrg: (org) => {
      haptic.tick();
      Keyboard.dismiss();
      const title = org.title.replace(/[«»"]/g, '').trim() || org.title;
      const cityPart = org.region ? ` (${org.region})` : '';
      const q = prefsStore.get().lang === 'ru'
        ? `Расскажи подробнее о заведении «${title}»${cityPart}: сертификат ДУМК, срок действия, адреса филиалов и особенности меню.`
        : `«${title}»${cityPart} мекемесі туралы толығырақ айтып бер: ҚМДБ сертификаты, мерзімі, филиал мекенжайлары мен ерекшеліктері.`;
      void ask(q, undefined, { pickedOrg: org, city: org.region || undefined });
    },
    onSelectProduct: (p) => {
      Keyboard.dismiss();
      setPlus(false);
      setPickedProduct(p);
    },
    onSuggest: (q) => send(q),
    onHold: (m, at) => { haptic.medium(); setPlus(false); setOwn({ m, at }); },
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
    if (a === 'report') setReportTarget(m);
    else if (a === 'share') openShare(m);
    else if (a === 'copy') { Clipboard.setStringAsync(asText(m)); showToast(t('menu.copied')); }
    else if (a === 'save') save(m);
    else if (a === 'up' || a === 'down') handleFeedback(m, a);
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
          : <ChatThread key={id} turns={turns} busy={loading} actions={actions} layout={scroll.layout} room={scroll.room} flying={launch?.id} held={activeOwn?.m.id} later={launch ? 380 : 0} />}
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

      {toast ? (
        <Animated.View pointerEvents="none" entering={show} exiting={hide}
          style={{ position: 'absolute', alignSelf: 'center', top: top + HEADER + 8, paddingHorizontal: 16, paddingVertical: 8, borderRadius: 999, backgroundColor: c.textPrimary }}>
          <Text style={{ ...type.labelStrong, color: c.bgBase }}>{toast}</Text>
        </Animated.View>
      ) : null}

      {!empty && !covered ? <BarFade height={inputH} bottom={pad} /> : null}
      <View collapsable={false} onLayout={(e) => { const h = e.nativeEvent.layout.height; setInputH(h); if (!text && !photo && !activeEdit) setRestH(h); }} style={{ paddingHorizontal: 16, paddingTop: 4, paddingBottom: 6, gap: 6, opacity: covered ? 0 : 1 }}>
        {activeEdit ? <EditStrip more={activeEdit.more} onCancel={cancelEdit} /> : null}
        {photo ? <PhotoStrip uris={[photo.uri]} onRemove={() => setPhoto(null)} onOpen={openPhoto} /> : null}
        <View onLayout={(e) => { const { y, height } = e.nativeEvent.layout; setBar({ y, h: height }); }}>
        <InputBar
          inputRef={input} shed={shed}
          value={text} onChangeText={setText} hasAttachment={!!photo} busy={!!loading}
          listening={voice.recording} elapsedMs={voice.elapsedMs} samples={voice.samples} level={voice.level}
          placeholder={voice.recording ? t('chat.listening') : t('chat.placeholder')}
          plusOpen={plus} onPlus={() => setPlus((v) => !v)} onSend={() => send()} onStop={() => stop(id)}
          onMic={voice.toggle} onCancelRecord={() => { void voice.cancel(); }} onFinishRecord={() => { void voice.finish(); }}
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
      {activeOwn ? (
        <>
          <Pressable onPress={() => setOwn(null)} accessibilityLabel="close" style={{ position: 'absolute', inset: 0 }} />
          <Animated.View entering={fromAbove} exiting={hide} style={{ position: 'absolute', right: BUBBLE.edge, top: ownTop(activeOwn.at, head, areaH - pad - inputH) }}>
            <OwnMenu canEdit={!!activeOwn.m.text && !activeOwn.m.text.startsWith('📍')} onCopy={() => { const txt = activeOwn.m.text || activeOwn.m.transcript || ''; if (txt) void Clipboard.setStringAsync(txt); }} onEdit={() => startEdit(activeOwn.m)} onClose={() => setOwn(null)} />
          </Animated.View>
        </>
      ) : null}
      <ProductDetailModal
        product={pickedProduct}
        variant={pickedProduct?.status === 'restaurant' ? 'place' : 'manufacturer'}
        city={prefsStore.get().city || ''}
        onClose={() => setPickedProduct(null)}
        onZoomPhoto={(uri) => { setPickedProduct(null); openPhoto(uri); }}
        onOpenOrg={actions.onOpenOrg}
        onSelectProduct={(p) => setPickedProduct(p)}
        onAskAi={(q) => send(q)}
      />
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
