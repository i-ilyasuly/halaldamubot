import React, { useRef, useState } from 'react';
import { Platform, Pressable, ScrollView, View } from 'react-native';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardVisible } from '../../src/theme/useKeyboard';
import { REF } from '../../src/theme/tokens';
import { MenuButton } from '../../src/components/MenuButton';
import { ChatEmpty } from '../../src/components/ChatEmpty';
import { InputBar } from '../../src/components/InputBar';
import { Chip } from '../../src/components/Chip';
import { ChatThread, Message } from '../../src/components/ChatThread';
import { toCardModel } from '../../src/components/cardModel';
import { CardModel } from '../../src/components/AnswerCard';
import { ApiItem as Item } from '../../src/api/client';
import { api, ApiItem } from '../../src/api/client';
import * as Location from 'expo-location';
import { router } from 'expo-router';
import { PlacesData } from '../../src/places/PlacesParts';
import { toPlaceItem, toPlaceDetail } from '../../src/places/mapPlaces';
import { placesStore } from '../../src/places/store';
import { t } from '../../src/i18n';
import { NoResult, OfflineBanner } from '../../src/states/StateParts';
import { ContextMenu, Dim, HoldFx, MenuAction, PhotoStrip, PlusAction, PlusMenu, ReportSheet } from '../../src/menu/MenuParts';
import { dimStore } from '../../src/menu/dimStore';
import { overlayStore } from '../../src/menu/overlayStore';
import { shareStore } from '../../src/share/shareStore';
import { savedStore } from '../../src/saved/savedStore';
import * as Clipboard from 'expo-clipboard';
import { Step } from '../../src/steps/StepsParts';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';

// Вебте (тек салыстыру үшін): ?chatTop=330 тізімнің жоғарғы бастамасын Figma-дағы нақты кадрмен теңестіреді.
function chatTopOverride(): number | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const v = new URLSearchParams(window.location.search).get('chatTop');
  return v === null ? null : Number(v);
}
const NOW = new Date(2026, 11, 21); // демо үшін тұрақты «бүгін» (Figma мысалдарына сәйкес)
const DEMO_CARDS: Record<string, { user: string; item: Item; override?: Partial<CardModel> }> = {
  halal: { user: 'Рахат шоколады халал ма?', item: { kind: 'company', id: 'd1', title: 'Рахат шоколады', status: 'active', date_end: '31.12.2027', region: '', address: '', lat: null, lon: null }, override: { subtitle: 'Өнім · «Рахат» АҚ, Алматы', bannerSub: 'ҚМДБ сертификатымен расталған · № 0451-KZ' } },
  soon: { user: 'Нұр сүті халал ма?', item: { kind: 'company', id: 'd2', title: 'Нұр сүті', status: 'active', date_end: '08.01.2027', region: '', address: '', lat: null, lon: null }, override: { subtitle: 'Өнім · «Нұр» ЖШС, Қарағанды' } },
  expired: { user: 'Рахат-Нан печеньесі', item: { kind: 'company', id: 'd3', title: 'Рахат-Нан печеньесі', status: 'expired', date_end: '12.03.2026', region: '', address: '', lat: null, lon: null }, override: { subtitle: 'Өнім · «Рахат-Нан» ЖК, Шымкент' } },
  revoked: { user: '«Арай» сосисоктары', item: { kind: 'company', id: 'd4', title: '«Арай» сосисоктары', status: 'revoked', date_end: '', region: '', address: '', lat: null, lon: null }, override: { subtitle: 'Бренд · «Арай» ЖШС', bannerSub: 'Бренд ҚМДБ ескерту тізімінде (мысал мәтін)', advice: 'Себеп: сертификатсыз «халал» белгісін қолданған (мысал).' } },
  addharam: { user: 'Фото: құрамы', item: { kind: 'additive', id: 'E120', title: 'E120', name: '', info: '', status: 'haram' }, override: { title: 'Құрам тексерілді', subtitle: 'Сканерленген фото · 6 қоспа', bannerSub: 'Құрамында E120 бар (мысал мәтін)', rows: [{ code: 'E120', label: 'Кармин · жәндіктен алынған бояу', tone: 'haram' }, { code: 'E330', label: 'Лимон қышқылы', tone: 'halal' }, { code: 'E471', label: 'Моно- және диглицеридтер', tone: 'doubt' }], buttons: [{ label: 'ҚМДБ-дан нақтылау', primary: true }, { label: 'Толық құрам', primary: false }] } },
  doubt: { user: 'E471 қоспасы не?', item: { kind: 'additive', id: 'E471', title: 'E471 қоспасы', name: 'эмульгатор', info: '', status: 'doubtful' }, override: { subtitle: 'Қоспа · эмульгатор', bannerSub: 'E471 шығу тегі анықталмаған (өсімдік / жануар)' } },
};
const DEMO_PLACES: PlacesData = {
  title: 'Жақын 3 халал орын табылды', radii: ['1 км', '2 км', '5 км'], active: 1, openLabel: 'Картада ашу',
  items: [
    { id: '1', title: '«Улан» кафесі', sub: 'Абай даңғ. 12 · 350 м', tone: 'halal', badge: 'Халал' },
    { id: '2', title: '«Арман» асханасы', sub: 'Жұмабаев к. 5 · 820 м', tone: 'halal', badge: 'Халал' },
    { id: '3', title: '«Дастархан»', sub: 'Сәтбаев к. 30 · 1,4 км', tone: 'warn', badge: 'Мерзімі таяу' },
  ],
};
function demoParams(): { msgs: Message[]; loading: boolean; text: string; none?: string; offline?: boolean; hold?: boolean; menu?: boolean; sheet?: boolean; plus?: boolean; photos?: number; steps?: Step[]; stepsOpen?: boolean } | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const q = new URLSearchParams(window.location.search);
  const demo = q.get('demo');
  if (demo === 'typing') return { msgs: [{ id: 'a', role: 'user', text: 'Рахат шоколады халал ма?' }, { id: 'b', role: 'assistant', text: 'Иә, «Рахат шоколады» ҚМДБ базасында тіркелген. Сертификат 31.12.2027 дейін жарамды.' }], loading: false, text: 'Алтын Дән ұны' };
  if (demo && demo.startsWith('card-')) {
    const d = DEMO_CARDS[demo.slice(5)];
    if (d) return { msgs: [{ id: 'a', role: 'user', text: d.user }, { id: 'b', role: 'assistant', text: '', card: { ...toCardModel(d.item, NOW), ...d.override } }], loading: false, text: '' };
  }
  if (demo === 'places-1') return { msgs: [{ id: 'a', role: 'user', text: 'Жақын жерде халал кафелер' }, { id: 'b', role: 'assistant', text: 'Жақын орындарды табу үшін орналасуыңыз керек.', ask: true }], loading: false, text: '' };
  if (demo === 'places-2') return { msgs: [{ id: 'a', role: 'assistant', text: '', places: DEMO_PLACES }], loading: false, text: '' };
  const lpUser: Message = { id: 'a', role: 'user', text: 'Рахат шоколады халал ма?' };
  if (demo === 'lp-1') return { msgs: [lpUser, { id: 'b', role: 'assistant', text: '', legacy: 'hl' }], loading: false, text: '', hold: true };
  if (demo === 'lp-2') return { msgs: [lpUser, { id: 'b', role: 'assistant', text: '', legacy: 'hl' }], loading: false, text: '', menu: true };
  if (demo === 'lp-3') return { msgs: [lpUser, { id: 'b', role: 'assistant', text: '', legacy: 'plain' }], loading: false, text: '', sheet: true };
  if (demo === 'state-1') return { msgs: [], loading: false, text: '', none: 'Рахатт шоколад' };
  if (demo === 'state-2') return { msgs: [{ id: 'a', role: 'user', text: 'Рахат шоколады халал ма?' }, { id: 'b', role: 'assistant', text: '', state: { kind: 'failed' } }], loading: false, text: '', offline: true };
  if (demo === 'state-4') return { msgs: [{ id: 'a', role: 'user', text: 'Алтын Дән ұны халал ма?' }, { id: 'b', role: 'assistant', text: '', state: { kind: 'error' } }], loading: false, text: '' };
  if (demo === 'state-6') return { msgs: [{ id: 'a', role: 'user', text: 'Қазақстан наны' }, { id: 'b', role: 'assistant', text: '', state: { kind: 'nodb', q: 'Қазақстан наны' } }], loading: false, text: '' };
  if (demo === 'plus-1') return { msgs: [], loading: false, text: '', plus: true };
  if (demo && demo.startsWith('photos-')) return { msgs: [], loading: false, text: '', photos: Number(demo.slice(7)) };
  if (demo === 'steps-1' || demo === 'steps-2') return { msgs: [{ id: 'a', role: 'user', text: 'Бұл өнімнің ҚМДБ халал сертификаты бар ма?' }, { id: 'b', role: 'assistant', text: 'Тексеріп беремін. Өнімнің атауын және өндіруші компанияны жазып жіберіңіз. Штрихкодын сканерден өткізсеңіз, тезірек табамын.' }, { id: 'c', role: 'user', text: 'Рахат шоколады, 100 г' }], loading: true, text: '', stepsOpen: demo === 'steps-2', steps: [{ kind: 'think', label: 'Сұрауды талдау', ms: 400, state: 'done' }, { kind: 'store', label: 'ҚМДБ базасынан іздеу', ms: 900, state: 'done' }, { kind: 'barcode', label: 'Штрихкодты тексеру…', head: 'Штрихкодты тексеріп жатыр…', state: 'active' }, { kind: 'pin', label: 'Жақын мекемелерді іздеу', state: 'pending' }] };
  if (demo === 'loading') return { msgs: [{ id: 'a', role: 'user', text: 'Алтын Дән ұны халал ма?' }], loading: true, text: '' };
  return null;
}

// Эталон (Figma, 393×852): мәзір y=56, hero y=170, чат тізімі y=120, жазу блогы төменнен 30px (пернетақтамен — 12px).
export default function ChatScreen() {
  const { c } = useTheme();
  const top = useTopInset();
  const kb = useKeyboardVisible();
  const demo = useRef(demoParams()).current;
  const [text, setText] = useState(demo?.text ?? '');
  const [messages, setMessages] = useState<Message[]>(demo?.msgs ?? []);
  const [loading, setLoading] = useState(demo?.loading ?? false);
  const [none, setNone] = useState<string | null>(demo?.none ?? null);
  const [offline, setOffline] = useState(demo?.offline ?? false);
  const lastQ = useRef('');
  const [menu, setMenu] = useState<{ y: number; card?: CardModel } | null>(demo?.menu ? { y: 370 } : null);
  const [sheet, setSheet] = useState(!!demo?.sheet);
  const [steps, setSteps] = useState<Step[] | undefined>(demo?.steps);
  const [plus, setPlus] = useState(!!demo?.plus);
  const [photos, setPhotos] = useState<string[]>(Array.from({ length: demo?.photos ?? 0 }, (_, i) => `demo:${i}`));
  const addPhotos = (uris: string[]) => setPhotos((p) => {
    const next = [...p, ...uris];
    if (next.length > 4) setMessages((m) => [...m, { id: `x${Date.now()}`, role: 'assistant', text: t('plus.max') }]);
    return next.slice(0, 4);
  });
  const onPlusPick = async (a: PlusAction) => {
    setPlus(false);
    try {
      if (a === 'cam') {
        const perm = await ImagePicker.requestCameraPermissionsAsync();
        if (!perm.granted) return;
        const r = await ImagePicker.launchCameraAsync({ quality: 0.7 });
        if (!r.canceled) addPhotos(r.assets.map((x) => x.uri));
      } else if (a === 'gal') {
        const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], allowsMultipleSelection: true, selectionLimit: Math.max(1, 4 - photos.length), quality: 0.7 });
        if (!r.canceled) addPhotos(r.assets.map((x) => x.uri));
      } else {
        const r = await DocumentPicker.getDocumentAsync({ type: 'image/*', multiple: true, copyToCacheDirectory: true });
        if (!r.canceled) addPhotos(r.assets.map((x) => x.uri));
      }
    } catch { /* таңдау бас тартылды немесе рұқсат жоқ */ }
  };
  React.useEffect(() => { dimStore.set(!!menu || sheet); return () => dimStore.set(false); }, [menu, sheet]);
  React.useEffect(() => {
    overlayStore.set(sheet ? <ReportSheet onCancel={() => setSheet(false)} onSubmit={() => setSheet(false)} /> : null);
    return () => overlayStore.set(null);
  }, [sheet]);
  const shareCard = (cm?: CardModel) => { if (!cm?.share) return; shareStore.set(cm.share); router.push('/share'); };
  const copyCard = (cm: CardModel) => { Clipboard.setStringAsync([cm.title, cm.bannerTitle, cm.bannerSub].join('\n')); };
  const cardActions = (cm: CardModel) => ({
    onLongPress: (y: number) => setMenu({ y, card: cm }),
    onShare: () => shareCard(cm),
    onCopy: () => copyCard(cm),
    onReport: () => setSheet(true),
  });
  const onMenuPick = (a: MenuAction) => {
    const cm = menu?.card;
    setMenu(null);
    if (a === 'report') setSheet(true);
    else if (a === 'share') shareCard(cm);
    else if (a === 'copy' && cm) copyCard(cm);
    else if (a === 'save' && cm) savedStore.add({ key: `${cm.title}|${cm.subtitle}`, group: 'product', title: cm.title, sub: cm.subtitle, badge: cm.bannerTitle, tone: cm.tone });
  };
  const [suggestions, setSuggestions] = useState<string[]>(demo?.text ? ['Алтын Дән ұны', 'Алтын Дән макарон'] : []);
  const scrollRef = useRef<any>(null);
  const aborted = useRef(false);
  const seq = useRef(0);

  const onChange = (v: string) => {
    setText(v);
    if (none) setNone(null);
    const q = v.trim();
    if (q.length < 3) { setSuggestions([]); return; }
    const my = ++seq.current;
    api.search(q).then((r) => {
      if (my !== seq.current) return;
      const seen = new Set<string>();
      setSuggestions(r.items.map((i) => i.title).filter((x) => x && !seen.has(x) && seen.add(x)).slice(0, 2));
    }).catch(() => setSuggestions([]));
  };

  const send = async (raw?: string) => {
    const q = (raw ?? text).trim();
    if ((!q && !photos.length) || loading) return;
    if (!q && photos.length) {
      const ph = photos;
      setMessages((m) => [...m, { id: `u${Date.now()}`, role: 'user', text: '', photos: ph }, { id: `a${Date.now()}`, role: 'assistant', text: t('plus.noPhoto') }]);
      setPhotos([]);
      return;
    }
    if (photos.length) { const ph = photos; setPhotos([]); setMessages((m) => [...m, { id: `u${Date.now()}p`, role: 'user', text: '', photos: ph }]); }
    aborted.current = false;
    lastQ.current = q;
    setNone(null);
    setMessages((m) => [...m, { id: `u${Date.now()}`, role: 'user', text: q }]);
    setText(''); setSuggestions([]);
    if (/жақын|рядом|near/i.test(q)) {
      setMessages((m) => [...m, { id: `k${Date.now()}`, role: 'assistant', text: t('place.askText'), ask: true }]);
      return;
    }
    const isCode = /^\d{8,14}$/.test(q);
    setSteps([{ kind: isCode ? 'barcode' : 'store', label: t(isCode ? 'step.barcode' : 'step.search'), head: t(isCode ? 'step.barcodeRun' : 'step.searchRun'), state: 'active' }]);
    setLoading(true);
    let card: CardModel | undefined;
    let state: Message['state'];
    let gone = false;
    try {
      const r = await api.search(q);
      setOffline(false);
      if (r.items.length) card = toCardModel(r.items[0]);
      else if (/^\d{8,14}$/.test(q)) state = { kind: 'nodb', q };
      else gone = true;
    } catch (e) {
      if (e instanceof TypeError) { setOffline(true); state = { kind: 'failed' }; } else state = { kind: 'error' };
    }
    if (aborted.current) return;
    setLoading(false);
    if (gone) { setMessages((m) => m.slice(0, -1)); setNone(q); return; }
    setMessages((m) => [...m, { id: `a${Date.now()}`, role: 'assistant', text: '', card, state }]);
  };
  const radiiKm = [1, 2, 5];
  const lastLoc = useRef<{ lat: number; lon: number } | null>(null);
  const loadPlaces = async (lat: number, lon: number, active: number) => {
    const r = await api.places(lat, lon, radiiKm[active], 3);
    if (!r.items.length) { setMessages((m) => [...m, { id: `p${Date.now()}`, role: 'assistant', text: t('place.none') }]); return; }
    placesStore.set(r.items.map((p) => toPlaceDetail(p)));
    const data: PlacesData = { title: t('place.found', { n: r.items.length }), radii: radiiKm.map((k) => t('place.km', { n: k })), active, items: r.items.map((p) => toPlaceItem(p)), openLabel: t('place.open') };
    setMessages((m) => [...m, { id: `p${Date.now()}`, role: 'assistant', text: '', places: data }]);
  };
  const onShare = async () => {
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') { setMessages((m) => [...m, { id: `e${Date.now()}`, role: 'assistant', text: t('place.noLoc') }]); return; }
      const pos = await Location.getCurrentPositionAsync({});
      lastLoc.current = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      setLoading(true);
      await loadPlaces(lastLoc.current.lat, lastLoc.current.lon, 1);
    } catch { setMessages((m) => [...m, { id: `e${Date.now()}`, role: 'assistant', text: t('chat.error') }]); }
    setLoading(false);
  };
  const onRadius = async (i: number) => {
    if (!lastLoc.current) return;
    setLoading(true);
    try { await loadPlaces(lastLoc.current.lat, lastLoc.current.lon, i); } catch { /* қате — чатта көрсетпейміз */ }
    setLoading(false);
  };
  const stop = () => { aborted.current = true; setLoading(false); };

  const retry = () => { const q = lastQ.current; if (!q) return; setMessages((m) => m.filter((x) => !x.state).slice(0, -1)); send(q); };
  const empty = messages.length === 0 && !loading && none === null;
  const showSuggestions = kb && suggestions.length > 0 && !loading;
  const chatTop = chatTopOverride() ?? (offline ? 190 : 120);

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ position: 'absolute', left: 20, top: top + (56 - REF.insetTop) }}>
        <MenuButton onPress={() => router.push('/profile')} />
      </View>
      {offline ? (
        <View style={{ position: 'absolute', left: 16, right: 16, top: top + (110 - REF.insetTop) }}><OfflineBanner /></View>
      ) : null}
      {empty ? (
        <View style={{ position: 'absolute', left: 0, right: 0, top: top + (170 - REF.insetTop), alignItems: 'center' }}>
          <ChatEmpty onPick={(s) => { setText(s); }} />
        </View>
      ) : none !== null ? (
        <View style={{ position: 'absolute', left: 16, right: 16, top: top + (250 - REF.insetTop) }}>
          <NoResult query={none} onScan={() => router.navigate('/scanner')} />
        </View>
      ) : (
        <ScrollView
          ref={scrollRef}
          onContentSizeChange={() => scrollRef.current?.scrollToEnd({ animated: true })}
          style={{ position: 'absolute', left: 0, right: 0, top: top + (chatTop - REF.insetTop), bottom: 80, zIndex: menu ? 2 : 0 }}
          contentContainerStyle={{ paddingHorizontal: 16 }}
          keyboardShouldPersistTaps="handled"
        >
          <ChatThread messages={messages} loading={loading} steps={steps} stepsOpen={demo?.stepsOpen} actions={{ onShare, onCity: () => setText(''), onRadius, onOpen: () => router.navigate('/places'), onRetry: retry, card: cardActions, onScan: () => router.navigate('/scanner'), onRetype: () => setText('') }} />
        </ScrollView>
      )}
      <View style={{ position: 'absolute', left: 16, right: 16, bottom: kb ? 12 : 30, gap: 8, zIndex: 2 }}>
        {showSuggestions ? (
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {suggestions.map((s) => <Chip key={s} label={s} onPress={() => send(s)} />)}
          </View>
        ) : null}
        {photos.length ? <PhotoStrip uris={photos} onRemove={(i) => setPhotos((p) => p.filter((_, k) => k !== i))} /> : null}
        <InputBar onPlus={() => setPlus((v) => !v)} hasAttachment={photos.length > 0} value={text} onChangeText={onChange} placeholder={offline ? t('st.offPlaceholder') : t('chat.placeholder')} busy={loading} onSend={() => send()} onStop={stop} />
      </View>
      {menu || sheet ? <View style={{ position: 'absolute', inset: 0, zIndex: sheet ? 4 : 1 }} pointerEvents="box-none"><Dim onPress={() => { setMenu(null); setSheet(false); }} /></View> : null}
      {menu ? (
        <View style={{ position: 'absolute', left: 120, top: Math.min(Math.max(menu.y, 120), 480), zIndex: 3 }}><ContextMenu onPick={onMenuPick} /></View>
      ) : null}
      {plus ? <Pressable onPress={() => setPlus(false)} style={{ position: 'absolute', inset: 0, zIndex: 1 }} /> : null}
      {plus ? <View style={{ position: 'absolute', left: 78, bottom: (kb ? 12 : 30) + 48 - 52 - (photos.length ? 90 : 0), zIndex: 1 }}><PlusMenu onPick={onPlusPick} highlight={demo?.plus ? 'gal' : undefined} /></View> : null}
      {demo?.hold ? <HoldFx /> : null}
    </View>
  );
}
