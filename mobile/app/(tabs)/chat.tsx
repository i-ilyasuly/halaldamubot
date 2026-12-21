import React, { useRef, useState } from 'react';
import { Platform, ScrollView, View } from 'react-native';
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
function demoParams(): { msgs: Message[]; loading: boolean; text: string } | null {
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
  const [suggestions, setSuggestions] = useState<string[]>(demo?.text ? ['Алтын Дән ұны', 'Алтын Дән макарон'] : []);
  const aborted = useRef(false);
  const seq = useRef(0);

  const onChange = (v: string) => {
    setText(v);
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
    if (!q || loading) return;
    aborted.current = false;
    setMessages((m) => [...m, { id: `u${Date.now()}`, role: 'user', text: q }]);
    setText(''); setSuggestions([]);
    if (/жақын|рядом|near/i.test(q)) {
      setMessages((m) => [...m, { id: `k${Date.now()}`, role: 'assistant', text: t('place.askText'), ask: true }]);
      return;
    }
    setLoading(true);
    let reply = '';
    let card: CardModel | undefined;
    try {
      const r = await api.search(q);
      if (r.items.length) card = toCardModel(r.items[0]); else reply = t('chat.notFound');
    } catch { reply = t('chat.error'); }
    if (aborted.current) return;
    setMessages((m) => [...m, { id: `a${Date.now()}`, role: 'assistant', text: reply, card }]);
    setLoading(false);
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

  const empty = messages.length === 0 && !loading;
  const showSuggestions = kb && suggestions.length > 0 && !loading;
  const chatTop = chatTopOverride() ?? 120;

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ position: 'absolute', left: 20, top: top + (56 - REF.insetTop) }}>
        <MenuButton onPress={() => router.push('/profile')} />
      </View>
      {empty ? (
        <View style={{ position: 'absolute', left: 0, right: 0, top: top + (170 - REF.insetTop), alignItems: 'center' }}>
          <ChatEmpty onPick={(s) => { setText(s); }} />
        </View>
      ) : (
        <ScrollView
          style={{ position: 'absolute', left: 0, right: 0, top: top + (chatTop - REF.insetTop), bottom: 80 }}
          contentContainerStyle={{ paddingHorizontal: 16 }}
          keyboardShouldPersistTaps="handled"
        >
          <ChatThread messages={messages} loading={loading} actions={{ onShare, onCity: () => setText(''), onRadius, onOpen: () => router.navigate('/places') }} />
        </ScrollView>
      )}
      <View style={{ position: 'absolute', left: 16, right: 16, bottom: kb ? 12 : 30, gap: 8 }}>
        {showSuggestions ? (
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {suggestions.map((s) => <Chip key={s} label={s} onPress={() => send(s)} />)}
          </View>
        ) : null}
        <InputBar value={text} onChangeText={onChange} placeholder={t('chat.placeholder')} busy={loading} onSend={() => send()} onStop={stop} />
      </View>
    </View>
  );
}
