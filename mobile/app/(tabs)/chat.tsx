import React, { useEffect, useRef, useState } from 'react';
import { Alert, BackHandler, Keyboard, Linking, Pressable, ScrollView, Share, Text, View } from 'react-native';
import { router } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardHeight } from '../../src/theme/useKeyboardHeight';
import { useTabSpace } from '../../src/components/TabBar';
import { type } from '../../src/theme/type';
import { MenuButton } from '../../src/components/MenuButton';
import { ChatEmpty } from '../../src/components/ChatEmpty';
import { InputBar } from '../../src/components/InputBar';
import { Icon } from '../../src/components/Icon';
import { ChatThread, ThreadActions } from '../../src/components/ChatThread';
import { FadeIn } from '../../src/components/FadeIn';
import { ContextMenu, Dim, MenuAction, PhotoStrip, PlusAction, PlusMenu, ReportSheet } from '../../src/menu/MenuParts';
import { dimStore } from '../../src/menu/dimStore';
import { overlayStore } from '../../src/menu/overlayStore';
import { shareStore } from '../../src/share/shareStore';
import { savedStore } from '../../src/saved/savedStore';
import { placesStore } from '../../src/places/store';
import { chatStore, useChats } from '../../src/chat/store';
import { Drawer } from '../../src/chat/Drawer';
import { HistoryView } from '../../src/chat/HistoryView';
import { ask, choose, Photo, radius, retry, shareLocation, stop } from '../../src/chat/send';
import type { Message } from '../../src/chat/types';
import { useVoice } from '../../src/voice/useVoice';
import { t } from '../../src/i18n';

const plain = (html: string) => html.replace(/<br\s*\/?>|<\/(p|li|h\d|tr|blockquote)>/gi, '\n').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').trim();
const asText = (m: Message) => (m.text || (m.html ? plain(m.html) : '') || (m.card ? [m.card.title, m.card.bannerTitle, m.card.bannerSub, m.card.advice].filter(Boolean).join('\n') : ''));

async function readBase64(uri: string): Promise<string | undefined> {
  try { return await new File(uri).base64(); } catch { return undefined; }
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
  const [inputH, setInputH] = useState(56);
  const [areaH, setAreaH] = useState(0);
  const scrollRef = useRef<any>(null);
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
    ask(q, photo ?? undefined);
  };

  const onPlusPick = async (a: PlusAction) => {
    setPlus(false);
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
    onCity: (city) => ask(city),
    onTypeCity: () => setText(''),
    onRadius: (i) => radius(id, i),
    onOpenMap: (m) => { if (m.placeDetails) placesStore.set(m.placeDetails); router.navigate('/places'); },
    onRetry: () => retry(id),
    onPick: (i) => choose(id, i),
    onScan: () => router.navigate('/scanner'),
    onReport: () => setSheet(true),
    onFeedback: () => {},
    onCopy: (m) => { Clipboard.setStringAsync(asText(m)); },
    onShare: openShare,
    onLongPress: (m, y) => { Keyboard.dismiss(); setMenu({ y, m }); },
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

  if (view === 'history') {
    return <View style={{ flex: 1, backgroundColor: c.bgBase, paddingBottom: kb ? kb : space }}><HistoryView top={top} /></View>;
  }
  const empty = !chat || (chat.messages.length === 0 && !loading);
  const pad = kb ? kb + 8 : space + 4;
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase, paddingBottom: pad }} onLayout={(e) => setAreaH(e.nativeEvent.layout.height)}>
      <View style={{ paddingTop: top + 6, paddingHorizontal: 14, paddingBottom: 6, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <MenuButton onPress={() => { Keyboard.dismiss(); overlayStore.set(<Drawer />); }} />
        {!empty ? (
          <Pressable onPress={() => { setText(''); setPhoto(null); chatStore.newChat(); }} accessibilityRole="button" accessibilityLabel={t('hist.new')}
            style={{ width: 36, height: 36, borderRadius: 18, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="pencil" color={c.iconMenu} size={16} />
          </Pressable>
        ) : null}
      </View>

      <ScrollView
        ref={scrollRef}
        style={{ flex: 1 }}
        contentContainerStyle={empty ? { flexGrow: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 } : { paddingHorizontal: 14, paddingTop: 6, paddingBottom: 12 }}
        onContentSizeChange={() => { if (!empty) scrollRef.current?.scrollToEnd({ animated: true }); }}
        keyboardShouldPersistTaps="handled"
      >
        {empty
          ? (kb ? <Text style={{ ...type.title, color: c.textPrimary }}>{t('chat.greeting')}</Text> : <ChatEmpty onPick={(s) => send(s)} />)
          : <ChatThread key={chat!.id} messages={chat!.messages} busy={loading} actions={actions} />}
      </ScrollView>

      <View onLayout={(e) => setInputH(e.nativeEvent.layout.height)} style={{ paddingHorizontal: 12, paddingTop: 4, paddingBottom: 4, gap: 6  }}>
        {photo ? <PhotoStrip uris={[photo.uri]} onRemove={() => setPhoto(null)} /> : null}
        <InputBar
          value={text} onChangeText={setText} hasAttachment={!!photo} busy={!!loading} listening={voice.listening}
          placeholder={voice.listening ? t('chat.listening') : t('chat.placeholder')}
          onPlus={() => setPlus((v) => !v)} onSend={() => send()} onStop={() => stop(id)} onMic={voice.toggle}
        />
      </View>

      {plus ? (
        <>
          <Pressable onPress={() => setPlus(false)} style={{ position: 'absolute', inset: 0, bottom: pad + inputH }} />
          <FadeIn style={{ position: 'absolute', left: 14, bottom: pad + inputH }}><PlusMenu onPick={onPlusPick} /></FadeIn>
        </>
      ) : null}
      {menu ? (
        <>
          <View style={{ position: 'absolute', inset: 0 }}><Dim onPress={() => setMenu(null)} /></View>
          <FadeIn style={{ position: 'absolute', right: 20, top: Math.max(top + 40, Math.min(menu.y - 80, areaH - 300)) }}>
            <ContextMenu onPick={onMenuPick} />
          </FadeIn>
        </>
      ) : null}
    </View>
  );
}
