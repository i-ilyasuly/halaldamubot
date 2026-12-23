import React, { useEffect, useRef, useState } from 'react';
import { Alert, BackHandler, Keyboard, Linking, Pressable, ScrollView, Share, Text, View } from 'react-native';
import { router } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import Animated, { FadeIn as ReFadeIn, FadeInDown, FadeOut, FadeOutDown, SlideInLeft, SlideOutLeft, ZoomIn, ZoomOut } from 'react-native-reanimated';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardHeight } from '../../src/theme/useKeyboardHeight';
import { useTabSpace } from '../../src/components/TabBar';
import { type } from '../../src/theme/type';
import { MenuButton } from '../../src/components/MenuButton';
import { FadeIn } from '../../src/components/FadeIn';
import { ChatEmpty } from '../../src/components/ChatEmpty';
import { InputBar } from '../../src/components/InputBar';
import { Icon } from '../../src/components/Icon';
import { ChatThread, ThreadActions } from '../../src/components/ChatThread';
import { ContextMenu, Dim, MenuAction, PhotoStrip, PlusAction, PlusMenu, ReportSheet } from '../../src/menu/MenuParts';
import { dimStore } from '../../src/menu/dimStore';
import { overlayStore } from '../../src/menu/overlayStore';
import { shareStore } from '../../src/share/shareStore';
import { savedStore } from '../../src/saved/savedStore';
import { placesStore } from '../../src/places/store';
import { chatStore, useChats } from '../../src/chat/store';
import { Drawer } from '../../src/chat/Drawer';
import { HistoryView } from '../../src/chat/HistoryView';
import { ask, choose, Photo, radius, retry, sendLocation, shareLocation, stop } from '../../src/chat/send';
import type { Message } from '../../src/chat/types';
import { prefsStore } from '../../src/prefs';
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

// Басып тұрғанда «Жаңа чат» атауы көрінеді, қолды жібергенде ашылады.
function NewChatButton({ onPress }: { onPress: () => void }) {
  const { c } = useTheme();
  const [hint, setHint] = useState(false);
  const held = useRef(false);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      {hint ? (
        <FadeIn style={{ paddingHorizontal: 14, height: 32, borderRadius: 16, backgroundColor: c.textPrimary, justifyContent: 'center' }}>
          <Text style={{ ...type.labelStrong, fontSize: 13, color: c.bgBase }}>{t('hist.new')}</Text>
        </FadeIn>
      ) : null}
      <Pressable
        onPress={() => { if (!held.current) onPress(); }}
        onPressIn={() => { held.current = false; }}
        onLongPress={() => { held.current = true; setHint(true); }}
        onPressOut={() => { setHint(false); if (held.current) onPress(); }}
        delayLongPress={300}
        accessibilityRole="button" accessibilityLabel={t('hist.new')}
        style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center', transform: [{ scale: pressed ? 0.92 : 1 }] })}>
        <Icon name="newchat" color={c.iconMenu} size={21} />
      </Pressable>
    </View>
  );
}

export default function ChatScreen() {
  const { c } = useTheme();
  const top = useTopInset();
  const kb = useKeyboardHeight();
  const space = useTabSpace();
  const { chats, currentId, view, busy } = useChats();
  const chat = chats.find((x) => x.id === currentId) ?? null;
  const loading = chat ? busy[chat.id] : undefined;
  const [text, setText] = useState('');
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [plus, setPlus] = useState(false);
  const [menu, setMenu] = useState<{ y: number; m: Message } | null>(null);
  const [sheet, setSheet] = useState(false);
  const [cityFor, setCityFor] = useState<string | null>(null); // қала таңдау: қайта жіберілетін сұрақ
  const [inputH, setInputH] = useState(56);
  const [areaH, setAreaH] = useState(0);
  const scrollRef = useRef<any>(null);
  const stick = useRef(true);
  const shown = useRef('');
  const [away, setAway] = useState(false);
  const voice = useVoice(setText, () => Alert.alert(t('chat.noVoice')));

  useEffect(() => { dimStore.set(!!menu || sheet); return () => dimStore.set(false); }, [menu, sheet]);
  useEffect(() => {
    if (!sheet) return;
    overlayStore.set(<ReportSheet onCancel={() => setSheet(false)} onSubmit={() => setSheet(false)} />);
    return () => overlayStore.set(null);
  }, [sheet]);
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (chatStore.get().view !== 'history') return false;
      chatStore.setView('chat');
      return true;
    });
    return () => sub.remove();
  }, []);
  useEffect(() => { if (kb) setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 50); }, [kb]);

  const send = (value?: string) => {
    const q = (value ?? text).trim();
    if ((!q && !photo) || loading) return;
    voice.cancel();
    setText(''); setPhoto(null); setPlus(false);
    stick.current = true;
    ask(q, photo ?? undefined);
  };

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
    if (cm) savedStore.add({ key: `${cm.title}|${cm.subtitle}`, group: 'product', title: cm.title, sub: cm.subtitle, badge: cm.bannerTitle, tone: cm.tone });
  };
  const id = chat?.id ?? '';
  const actions: ThreadActions = {
    onShareLocation: (q) => shareLocation(id, q),
    onCity: (city) => { prefsStore.set({ city }); ask(city); },
    onTypeCity: (q) => setCityFor(q ?? ''),
    onRadius: (i) => radius(id, i),
    onOpenMap: (m, i) => { if (m.placeDetails) placesStore.set(m.placeDetails, i ?? 0); router.navigate('/places'); },
    onRetry: () => retry(id),
    onPick: (i) => choose(id, i),
    onScan: () => router.navigate('/scanner'),
    onReport: () => setSheet(true),
    onFeedback: () => {},
    onCopy: (m) => { Clipboard.setStringAsync(asText(m)); },
    onShare: openShare,
    onMore: (m, y) => { Keyboard.dismiss(); setMenu({ y, m }); },
    onCardButton: (card, label) => {
      if (label === t('card.askQmdb')) Linking.openURL('tel:1511').catch(() => {});
      else ask(t('card.aboutAsk', { c: card.title }));
    },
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

  const empty = !chat || (chat.messages.length === 0 && !loading);
  const pad = kb ? kb + 8 : space + 4;
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase, paddingBottom: pad }} onLayout={(e) => setAreaH(e.nativeEvent.layout.height)}>
      <ScrollView
        ref={scrollRef}
        style={{ flex: 1 }}
        showsVerticalScrollIndicator={false}
        scrollEventThrottle={32}
        onScroll={(e) => {
          const { contentOffset, contentSize, layoutMeasurement } = e.nativeEvent;
          const gap = contentSize.height - layoutMeasurement.height - contentOffset.y;
          stick.current = gap < 80;
          setAway(gap > 120);
        }}
        contentContainerStyle={empty ? { flexGrow: 1, alignItems: 'stretch', justifyContent: 'center', paddingHorizontal: 16, paddingTop: top + HEADER } : { paddingHorizontal: 14, paddingTop: top + HEADER, paddingBottom: 12 }}
        // Пайдаланушы жоғары шығып оқып жатса, жауап жазылып жатқанда төмен тартпаймыз.
        onContentSizeChange={() => { if (!empty && stick.current) scrollRef.current?.scrollToEnd({ animated: shown.current === id }); shown.current = id; }}
        keyboardShouldPersistTaps="handled"
      >
        {empty
          ? (kb ? <Text style={{ ...type.title, color: c.textPrimary, textAlign: 'center' }}>{t('chat.greeting')}</Text> : <ChatEmpty onPick={(s) => send(s)} onScan={() => router.navigate('/scanner')} />)
          : <ChatThread key={chat!.id} messages={chat!.messages} busy={loading} actions={actions} />}
      </ScrollView>

      {/* Жоғарғы түймелер мәтіннің үстінде қалқып тұрады: чат бүкіл биіктікті алады. */}
      <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, top: 0, height: top, backgroundColor: c.bgBase, opacity: 0.92 }} />
      <View pointerEvents="box-none" style={{ position: 'absolute', left: 0, right: 0, top: top + 6, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <MenuButton onPress={() => { Keyboard.dismiss(); overlayStore.set(<Drawer />); }} />
        {!empty ? <NewChatButton onPress={() => { setText(''); setPhoto(null); chatStore.newChat(); }} /> : null}
      </View>

      <View onLayout={(e) => setInputH(e.nativeEvent.layout.height)} style={{ paddingHorizontal: 16, paddingTop: 4, paddingBottom: 6, gap: 6 }}>
        {photo ? <PhotoStrip uris={[photo.uri]} onRemove={() => setPhoto(null)} /> : null}
        <InputBar
          value={text} onChangeText={setText} hasAttachment={!!photo} busy={!!loading} listening={voice.listening}
          placeholder={voice.listening ? t('chat.listening') : t('chat.placeholder')}
          plusOpen={plus} onPlus={() => setPlus((v) => !v)} onSend={() => send()} onStop={() => stop(id)} onMic={voice.toggle}
        />
      </View>

      {away && !empty ? (
        <Animated.View entering={ZoomIn.duration(160)} exiting={ZoomOut.duration(140)} style={{ position: 'absolute', alignSelf: 'center', bottom: pad + inputH + 8 }}>
          <Pressable onPress={() => { stick.current = true; setAway(false); scrollRef.current?.scrollToEnd({ animated: true }); }} accessibilityRole="button" accessibilityLabel="down"
            style={{ width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault, elevation: 4 }}>
            <Icon name="arrowdown" color={c.textPrimary} size={18} />
          </Pressable>
        </Animated.View>
      ) : null}

      {plus ? (
        <>
          <Pressable onPress={() => setPlus(false)} style={{ position: 'absolute', inset: 0, bottom: pad + inputH }} />
          <Animated.View entering={FadeInDown.springify().damping(18).stiffness(220)} exiting={FadeOutDown.duration(130)} style={{ position: 'absolute', left: 16, bottom: pad + inputH }}>
            <PlusMenu onPick={onPlusPick} />
          </Animated.View>
        </>
      ) : null}
      <OptionSheet visible={cityFor !== null} title={t('chat.city')} options={CITIES.map((x) => ({ value: x, label: x }))}
        onClose={() => setCityFor(null)}
        onPick={(city) => { prefsStore.set({ city }); ask(cityFor || city, undefined, { city, silent: !!cityFor }); }} />
      {menu ? (
        <>
          <Animated.View entering={ReFadeIn.duration(160)} exiting={FadeOut.duration(130)} style={{ position: 'absolute', inset: 0 }}><Dim onPress={() => setMenu(null)} /></Animated.View>
          <Animated.View entering={ZoomIn.springify().damping(18).stiffness(240)} exiting={ZoomOut.duration(130)} style={{ position: 'absolute', right: 20, top: Math.max(top + 40, Math.min(menu.y - 260, areaH - 300)) }}>
            <ContextMenu onPick={onMenuPick} />
          </Animated.View>
        </>
      ) : null}

      {view === 'history' ? (
        <Animated.View entering={SlideInLeft.duration(220)} exiting={SlideOutLeft.duration(200)}
          style={{ position: 'absolute', inset: 0, backgroundColor: c.bgBase, paddingBottom: kb ? kb : space }}>
          <HistoryView top={top} />
        </Animated.View>
      ) : null}
    </View>
  );
}
