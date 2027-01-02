import * as Location from 'expo-location';
import { File } from 'expo-file-system';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, askAgent, AgentItem, ApiProduct, AgentUnavailable, DailyLimit } from '../api/client';
import { authStore } from '../auth/authStore';
import { toCardModel } from '../components/cardModel';
import { aboutDist, toPlaceDetail, toPlaceItem, walkSpan } from '../places/mapPlaces';
import { placesStore } from '../places/store';
import { getLang, t } from '../i18n';
import { chatStore, uid } from './store';
import { installId } from './installId';
import type { Message } from './types';
import { prefsStore } from '../prefs';
import { searchOffline } from '../offline';
import { matchCity } from '../places/cities';
import { branchParts, metres, rowAddress, sameBrand } from '../places/address';
import type { ThinkKind } from '../theme/glyphs';
import { haptic } from '../theme/haptics';

export type Photo = { uri: string; base64?: string; mime?: string };
export type VoiceInput = { uri: string; base64: string; mime: string; durationMs: number; peaks: number[] };
// id — экранда ұшып бара жатқан көпіршіктің хабарламасы; replace — осы хабарлама өзгертілді.
type Extra = { lat?: number; lon?: number; city?: string; silent?: boolean; id?: string; replace?: string; source?: 'voice'; audio?: VoiceInput; pickedOrg?: Extract<AgentItem, { kind: 'company' }> };

const NEARBY = /жақын|маңай|рядом|ближайш|near/i;
/** «Маңайда халал кафе бар ма?» — карта. Ал ұзын хабарламаның ішіндегі «ең жақыны» деген сөз әлі сұрақ емес: оған ЖИ жауап береді (Патша, 2026-12-27). */
const asksNearby = (q: string) => NEARBY.test(q) && q.length <= 100 && q.trim().split(/\s+/).length <= 12 && !q.trim().includes('\n');
const RADII = [1, 2, 5];
const BRAND_RADII = [2, 5, 30]; // белгілі бір мекеме сұралса, қала түгел қаралады
const START_KM = 2; // екі тізімде де бар
const running = new Map<string, AbortController>();
const bot = (m: Partial<Message>): Message => ({ id: uid(), role: 'assistant', text: '', ...m });

// Нәтижелер: бір қоспа болса — толық карточка, ал мекеме(лер) — нөмірсіз не тізімді ListCard (басқанда мекеме беті ашылады).
function results(items: AgentItem[]): Partial<Message> {
  if (items.length === 1 && items[0].kind !== 'company') return { card: toCardModel(items[0]) };
  return items.length ? { choices: items } : {};
}

const cleanMatch = (s: string) => s.toLowerCase().replace(/[«»"'`.,!?;:()]/g, '').replace(/\s+/g, ' ').trim();

async function classic(chatId: string, q: string, photo?: Photo) {
  if (photo) { chatStore.add(chatId, bot({ text: t('plus.noPhoto') })); return; }
  if (!q) { chatStore.add(chatId, bot({ state: { kind: 'error' } })); return; }
  if (/^(\d{8}|\d{12,14})$/.test(q)) {
    const b = await api.barcode(q);
    if (b.match === 'product' && b.products?.length) {
      chatStore.add(chatId, bot({ products: b.products }));
      chatStore.remember(chatId, q, b.products.map((p) => p.name).join(', '));
      return;
    }
    if (b.match === 'possible' && b.candidates.length) {
      chatStore.add(chatId, bot({ ...results(b.candidates), text: b.disclaimer || t('scan.possible') }));
      chatStore.remember(chatId, q, b.candidates.slice(0, 5).map((i) => i.title).join(', '));
      return;
    }
    chatStore.add(chatId, bot({ state: { kind: 'nodb', q } }));
    return;
  }
  const r = await api.search(q);
  const singleExact = r.items.length === 1 && cleanMatch(r.items[0].title) === cleanMatch(q);
  // Сөздік іздеу сұрақтың мәнін түсінбейді («Желатин халал ма?» → «Halal Jelly Shop», Халал): орын табылса, оның жауап емес екені айтылады.
  if (!singleExact && r.items.some((i) => i.kind === 'company')) {
    chatStore.add(chatId, bot({ choices: r.items, text: t('chat.similar') }));
    chatStore.remember(chatId, q, r.items.slice(0, 5).map((i) => i.title).join(', '));
  } else if (r.items.length) {
    chatStore.add(chatId, bot({ ...results(r.items), text: r.items.length > 1 ? t('chat.pick', { n: r.items.length }) : '' }));
    chatStore.remember(chatId, q, r.items.slice(0, 5).map((i) => i.title).join(', '));
  } else {
    chatStore.add(chatId, bot({ text: t('chat.notFound') }));
  }
}

export async function ask(raw: string, photo?: Photo, extra: Extra = {}) {
  const q = raw.trim();
  const audio = extra.audio;
  if (!q && !photo && !audio) return;
  const chatId = chatStore.ensure(q || (audio ? t('chat.voiceMsg') : t('chat.photo')));
  if (chatStore.get().busy[chatId]) return;
  await prefsStore.ready();
  // Бот «қай қала?» деп сұрағанда жазылған қала есте қалады.
  const asked = chatStore.get().chats.find((c) => c.id === chatId)?.messages.slice(-1)[0]?.cities;
  const typed = matchCity(q);
  if (asked && typed) prefsStore.set({ city: typed });
  const userMsgId = extra.id ?? uid();
  if (!extra.silent) {
    const mine: Message = {
      id: userMsgId,
      role: 'user',
      text: q,
      photos: photo ? [photo.uri] : undefined,
      photoMime: photo?.mime,
      audio: audio ? { uri: audio.uri, durationMs: audio.durationMs, mime: audio.mime, peaks: audio.peaks } : undefined,
      pickedOrg: extra.pickedOrg,
    };
    if (extra.replace) chatStore.replaceFrom(chatId, extra.replace, mine); else chatStore.add(chatId, mine);
  }
  if (q && !photo && !audio && asksNearby(q) && extra.lat === undefined) {
    // Рұқсат бұрын берілген болса — қайта сұрамай, бірден көрсетеміз.
    const granted = await Location.getForegroundPermissionsAsync().then((p) => p.status === 'granted').catch(() => false);
    if (granted) { await shareLocation(chatId, q); return; }
    // Қала белгілі болса, агент сол қала бойынша жауап береді; әйтпесе орналасу не қала сұралады.
    if (!prefsStore.get().city) { chatStore.add(chatId, bot({ text: t('place.askText'), ask: true, question: q })); return; }
  }
  const stopper = new AbortController();
  running.set(chatId, stopper);
  // Сұрақта штрихкод жазылса (8 не 12–14 сан), базадан іздеу — сол штрихкодты тексеру.
  const code = !photo && !audio && /(?<!\d)(\d{8}|\d{12,14})(?!\d)/.test(q);
  chatStore.setBusy(
    chatId,
    t(audio ? 'step.listenRun' : photo ? 'step.photoRun' : code ? 'step.barcodeRun' : 'step.think'),
    audio ? 'listen' : photo ? 'photo' : code ? 'barcode' : 'think',
  );
  // Жауап келе бастағанда бірден көрсетіледі, соңында карточкалармен толықтырылады.
  let draft: string | null = null;
  let heardText = '';
  const show = (p: Partial<Message>) => {
    if (stopper.signal.aborted) return;
    if (draft) { chatStore.patch(chatId, draft, p); return; }
    const m = bot({ ...p, streaming: true });
    draft = m.id;
    chatStore.add(chatId, m);
  };
  const STEPS = {
    listen: 'step.listenRun',
    search: code ? 'step.barcodeRun' : 'step.searchRun',
    web: 'step.web',
    places: 'step.placesRun',
    photo: 'step.photoRun',
    barcode: 'step.barcodeRun',
    think: 'step.think',
  } as const;
  const STEP_ICON = {
    listen: 'listen',
    search: code ? 'barcode' : 'base',
    web: 'web',
    places: 'places',
    photo: 'photo',
    barcode: 'barcode',
    think: 'think',
  } as const;
  const pickThinkIcon = (step: string, label: string): ThinkKind => {
    const s = label.toLowerCase();
    if (step === 'listen' || /аудио|дауыс|тыңда|слуша|распозна/.test(s)) return 'listen';
    if (/қара тізім|ч[её]рн\w* спис|бұзуш|нарушител/.test(s)) return 'blacklist';
    if (/fatua|пәтуа|фетв|мүфтият|муфтият/.test(s)) return 'fatwa';
    if (/тауар|өнім|товар|продукт|мәзір|меню|паспорт/.test(s)) return 'products';
    if (/қоспа|добавк|құрам|состав|\be\s?\d{3}/i.test(s)) return 'additive';
    if (/байланыс|контакт|телефон|нөмір|номер/.test(s)) return 'contact';
    if (/сертификат|куәлік|реестр/.test(s)) return 'cert';
    if (step === 'barcode' || /штрих|barcode/.test(s)) return 'barcode';
    if (step === 'photo' || /сурет|фото/.test(s)) return 'photo';
    if (step === 'places' || /жақын|филиал|қала|орын|карта|город|рядом/.test(s)) return 'places';
    if (step === 'web' || /сайт|интернет|веб/.test(s)) return 'web';
    if (step === 'search' || /база|ізделуде|поиск/.test(s)) return code ? 'barcode' : 'base';
    if (/жазылуда|пишет|печатает/.test(s)) return 'write';
    return STEP_ICON[step as keyof typeof STEP_ICON] ?? 'think';
  };
  let begun = false;
  const handlers = {
    onDelta: (html: string) => { show({ html, ...(heardText ? { transcript: heardText } : {}) }); },
    onStatus: (step: string, label?: string) => {
      if ((code || photo) && !begun && step === 'think') return; // сурет не штрихкод жіберілсе, алғашқы қадамы — соны қарау
      begun = true;
      if (stopper.signal.aborted) return;
      const key = step as keyof typeof STEPS;
      const clean = (label || '').trim();
      const text = clean || t(STEPS[key] ?? 'step.think');
      chatStore.setBusy(chatId, text, pickThinkIcon(step, text));
    },
    onTranscript: (tr: string) => {
      const clean = tr.trim();
      if (!clean || stopper.signal.aborted) return;
      heardText = clean;
      if (!extra.silent) chatStore.patch(chatId, userMsgId, { transcript: clean });
      show({ transcript: clean });
    },
    // Мекемелер тізімі мәтіннен бұрын келеді: соңында бет өзгеріп кетпейді.
    onItems: (items: AgentItem[]) => show(results(items)),
    onProducts: (products: ApiProduct[]) => show({ products }),
    // Атауды пайдаланушы өзі өзгертпеген болса ғана ауыстырамыз.
    onTitle: (title: string, icon?: string) => { if (chatStore.get().chats.find((c) => c.id === chatId)?.title === autoTitle) chatStore.name(chatId, title, icon); },
  };
  const before = chatStore.get().chats.find((c) => c.id === chatId);
  const autoTitle = before?.title;
  try {
    const chat = chatStore.get().chats.find((c) => c.id === chatId);
    const accessToken = await authStore.getAccessToken().catch(() => null);
    const knownLoc = extra.lat !== undefined && extra.lon !== undefined ? { lat: extra.lat, lon: extra.lon } : await silentKnownLocation().catch(() => null);
    const r = await askAgent({
      text: q, lang: getLang() === 'ru' ? 'ru' : 'kz', history: (chat?.memory ?? []).map(({ role, text }) => ({ role, text })), want_title: !chat?.memory.length,
      lat: knownLoc?.lat, lon: knownLoc?.lon, city: extra.city || prefsStore.get().city || undefined,
      image_b64: photo?.base64, image_mime: photo?.mime,
      audio_b64: audio?.base64, audio_mime: audio?.mime,
      source: audio ? 'voice' : extra.source,
    }, await installId(), stopper.signal, handlers, accessToken);
    if (stopper.signal.aborted) return;
    if (r.saved_city) prefsStore.set({ city: r.saved_city });
    const finalTranscript = (r.transcript || heardText || '').trim();
    if (finalTranscript && !extra.silent) chatStore.patch(chatId, userMsgId, { transcript: finalTranscript });
    const effectiveQuestion = q || finalTranscript;
    const hasVs = !!(r.comparison && r.comparison.left && r.comparison.right);
    const answer: Partial<Message> = {
      // Алдын ала шыққан тізім соңғы жауапқа қайшы болса, алынып тасталады; VS карточкасы тұрғанда қайталама тізім шықпайды.
      text: r.text, html: r.html, streaming: false, card: undefined, choices: undefined,
      transcript: finalTranscript || undefined,
      ...(hasVs ? {} : results(r.items)),
      entities: r.items?.length ? r.items : undefined,
      products: r.products?.length ? r.products : undefined,
      alternatives: r.alternatives?.length ? r.alternatives : undefined,
      suggestions: r.suggestions?.length ? r.suggestions : undefined,
      comparison: hasVs ? (r.comparison ?? undefined) : undefined,
      xray: r.xray?.length ? r.xray : undefined,
      links: r.html ? undefined : r.links.length ? r.links : undefined,
      cities: r.needs_city || undefined,
      cityList: r.needs_city && r.available_cities?.length ? r.available_cities : undefined,
      ask: r.needs_location && extra.lat === undefined && !prefsStore.get().city ? true : undefined,
      question: r.needs_city || r.needs_location ? effectiveQuestion : undefined,
      tools: r.tools?.length ? r.tools : undefined,
    };
    if (draft) chatStore.patch(chatId, draft, answer); else chatStore.add(chatId, bot(answer));
    chatStore.remember(chatId, effectiveQuestion || (audio ? t('chat.voiceMsg') : t('chat.photo')), r.memory);
    // Семантикалық діріл: харам/тоқтатылған не ҚМДБ белгісі расталмаған ескертуде айқын тактильді белгі.
    const htmlStr = r.html || '';
    const hasHardDanger =
      r.items?.some((it) => (it.kind === 'company' && it.status === 'revoked') || (it.kind === 'additive' && it.status === 'haram')) ||
      /<(?:p|blockquote)[^>]*>\s*❌/i.test(htmlStr);
    const hasWarn =
      !hasHardDanger && (
        r.items?.some((it) => (it.kind === 'company' && it.status === 'expired') || (it.kind === 'additive' && it.status === 'doubtful')) ||
        /<blockquote[^>]*>\s*⚠️/i.test(htmlStr) ||
        /<p[^>]*>\s*⚠️/i.test(htmlStr)
      );
    if (hasHardDanger) haptic.error();
    else if (hasWarn) haptic.warning();
  } catch (e) {
    if (stopper.signal.aborted) return;
    if (draft) chatStore.drop(chatId, (m) => m.id === draft);
    try {
      if (e instanceof DailyLimit) { haptic.warning(); chatStore.add(chatId, bot({ text: t('chat.limit') })); }
      else if (e instanceof AgentUnavailable) await classic(chatId, q, photo);
      else throw e instanceof Error && /network|fetch|connect|unable|timeout/i.test(e.message) ? new TypeError(e.message) : e;
    } catch (err) {
      const local = err instanceof TypeError && !photo && !audio ? await searchOffline(q) : null;
      if (local?.length) { chatStore.add(chatId, bot({ text: t('chat.offline'), ...results(local) })); return; }
      haptic.error();
      chatStore.add(chatId, bot({ state: { kind: err instanceof TypeError ? 'failed' : 'error' } }));
    }
  } finally {
    if (running.get(chatId) === stopper) { running.delete(chatId); chatStore.setBusy(chatId, null); }
  }
}

export function stop(chatId: string) {
  haptic.medium();
  running.get(chatId)?.abort();
  // Жазылып үлгерген бөлігі қалады және келесі сұрақтар үшін жадқа жазылады.
  const chat = chatStore.get().chats.find((c) => c.id === chatId);
  const partial = chat?.messages.filter((m) => m.streaming) ?? [];
  partial.forEach((m) => chatStore.patch(chatId, m.id, { streaming: false }));
  const lastPartial = partial[partial.length - 1];
  const lastUser = chat?.messages.filter((m) => m.role === 'user').pop();
  const body = lastPartial ? (lastPartial.text || (lastPartial.html ? lastPartial.html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim() : '')) : '';
  if (lastUser && body) chatStore.remember(chatId, lastUser.text || lastUser.transcript || t('chat.photo'), body.slice(0, 600));
  running.delete(chatId);
  chatStore.setBusy(chatId, null);
}

export async function retry(chatId: string) {
  const chat = chatStore.get().chats.find((c) => c.id === chatId);
  const last = chat?.messages.filter((m) => m.role === 'user').pop();
  if (!last) return;
  chatStore.drop(chatId, (m) => !!m.state);
  let pic: Photo | undefined;
  const uri = last.photos?.[0];
  if (uri) {
    try {
      const base64 = await new File(uri).base64();
      if (base64) pic = { uri, base64, mime: last.photoMime ?? 'image/jpeg' };
    } catch { /* кэш суреті өшіп қалған болса, тек мәтінмен қайталаймыз */ }
  }
  let audioIn: VoiceInput | undefined;
  if (last.audio?.uri) {
    try {
      const base64 = await new File(last.audio.uri).base64();
      if (base64) {
        audioIn = {
          uri: last.audio.uri,
          base64,
          mime: last.audio.mime ?? 'audio/mp4',
          durationMs: last.audio.durationMs,
          peaks: last.audio.peaks ?? [],
        };
      }
    } catch { /* аудио файлы табылмаса */ }
  }
  await ask(last.text || (!audioIn ? last.transcript || '' : ''), pic, { silent: true, audio: audioIn });
}

export function choose(chatId: string, item: AgentItem) {
  // Филиал таңдалса, қайсысы екені хабарламадан көрінуі керек.
  const said = item.kind === 'company' && item.address ? `${item.title}, ${branchParts(item.address).street}` : item.title;
  chatStore.add(chatId, { id: uid(), role: 'user', text: said }, bot({ card: toCardModel(item) }));
  chatStore.remember(chatId, said, `${item.title} [${item.id}]`);
}

/** «Маған ең жақыны»: тізімді қашықтыққа қарай реттейді. false — орналасу анықталмады. */
export async function nearestFirst(chatId: string, m: Message): Promise<boolean> {
  const loc = await currentLocation().catch(() => null);
  if (!loc || !m.choices) return false;
  const far = (it: AgentItem) => it.distance_m ?? Number.MAX_SAFE_INTEGER;
  const choices = m.choices.map((it) => (it.kind === 'company' && typeof it.lat === 'number' && typeof it.lon === 'number' ? { ...it, distance_m: metres(loc, { lat: it.lat, lon: it.lon }) } : it));
  chatStore.patch(chatId, m.id, { choices: choices.sort((a, b) => far(a) - far(b)) });
  // Тізімнің ішінде орын ауысқаны байқалмауы мүмкін: ең жақыны сөзбен айтылып, картасымен бірге жаңа жауап болып келеді (Патша, 2026-12-27).
  const placed = choices.flatMap((it) => (it.kind === 'company' && it.distance_m !== undefined && (it.status === 'active' || it.status === 'expired')
    ? [{ id: it.id, title: it.title, address: it.address, region: it.region, status: it.status, date_end: it.date_end, lat: it.lat ?? null, lon: it.lon ?? null, distance_m: it.distance_m, approx: it.approx, image_url: it.image_url }] : []))
    .sort((a, b) => Number(b.status === 'active') - Number(a.status === 'active') || a.distance_m - b.distance_m);
  const best = placed[0];
  if (!best) {
    chatStore.add(chatId, bot({ text: t('place.nonePlaced') }));
    return true;
  }
  const branch = sameBrand(m.choices);
  const title = best.title.replace(/[«»"]/g, '').trim();
  const walk = walkSpan(best.distance_m);
  const say = [t('place.nearestSay', { b: title, a: branchParts(best.address || best.region).street, d: aboutDist(best.distance_m) }),
    walk === 'few' ? t('place.nearestFew') : walk === 'far' ? t('place.nearestFar') : t('place.nearestWalk', { n: `${walk.from}–${walk.to}` }),
    best.status === 'expired' ? t('place.nearestExpired') : best.date_end ? t('place.nearestCert', { d: best.date_end }) : ''].filter(Boolean).join(' ');
  chatStore.add(chatId, { id: uid(), role: 'user', text: t('place.toMe') }, bot({
    placeDetails: placed.map((p) => toPlaceDetail(p)),
    places: {
      title: '', say, radii: [], active: 0, total: placed.length, kind: 'visit', brand: branch ? title : undefined, me: loc, km: Math.min(8, Math.max(1, (placed[Math.min(2, placed.length - 1)].distance_m / 1000) * 1.1)), // алғашқы үшеуі кадрға сыяды
      items: placed.slice(0, 3).map((p) => toPlaceItem(p, new Date(), branch)), openLabel: t('place.showMap'),
    },
  }));
  chatStore.remember(chatId, t('place.toMe'), say);
  return true;
}

// Сұрақта не ізделгені: кафе сұраса, дүкен мен өндіріс шықпайды.
type Kind = 'eat' | 'shop' | 'visit';
const kindOf = (q?: string): Kind =>
  /кафе|мейрамхана|асхана|тамақ|ресторан|столов|поесть|покушать|донер|бургер|пицц|cafe|restaurant/i.test(q ?? '') ? 'eat' : /дүкен|маркет|магазин|shop|store/i.test(q ?? '') ? 'shop' : 'visit';
const HEADS = { eat: 'place.withinEat', shop: 'place.withinShop', visit: 'place.within' } as const;

/** Орын жіберілгенде сөз қай мекеме туралы екені: осы сұрақ, бұрынғы сұрақ, сосын соңғы жауаптағы мекеме.
 *  Бұрын бұл ұмытылып, Bahandi сұралса да кез келген жақын орын шығатын (Патша, 2026-12-26). */
function aboutOf(chatId: string, q?: string): string {
  const lines = [q ?? ''];
  // «Жақын маңдағы халал кафелер» — жаңа сұрақ, бұрынғы мекемеге қатысы жоқ; «ең жақыны қайсы?» — соның жалғасы.
  const fresh = !!q && (kindOf(q) !== 'visit' || /орын|жер|мекеме|мест|завед|place/i.test(q));
  if (!fresh) {
    const past = chatStore.get().chats.find((c) => c.id === chatId)?.messages ?? [];
    const said = past.filter((m) => m.role === 'user' && !m.text.startsWith('📍') && m.text !== q).pop();
    const last = past.filter((m) => m.role === 'assistant' && (m.choices || m.card || m.text || m.html)).pop();
    lines.push(said?.text ?? '');
    if (last?.choices && sameBrand(last.choices)) lines.push(last.choices[0].title);
    else if (last?.card?.place) lines.push(last.card.title);
  }
  return lines.map((l) => l.replace(/\s+/g, ' ').trim().slice(0, 120)).filter(Boolean).join('\n');
}

type Want = { kind: Kind; about?: string };
const radiiOf = (brand?: string) => (brand ? BRAND_RADII : RADII);

/** wider — бұл радиуста ештеңе жоқ болса, келесі радиус өзі қаралады (пайдаланушы радиусты өзі таңдамаған кезде). */
async function nearby(chatId: string, lat: number, lon: number, km: number, want: Want, wider: boolean, into?: string) {
  const { kind, about } = want;
  let r = await api.places(lat, lon, km, 3, kind, about);
  const brand = r.brand || undefined; // мекеме аталмаса, сервер сүзбей, жақын орындарды береді
  const radii = radiiOf(brand);
  let active = Math.max(0, radii.indexOf(km));
  if (!r.items.length && wider) {
    // Кеңірек радиустар қатар сұралады; ішінен орын табылған ең кішісі алынады.
    const next = await Promise.all(radii.slice(active + 1).map((k) => api.places(lat, lon, k, 3, kind, about)));
    const hit = next.findIndex((x) => x.items.length);
    if (next.length) { active += hit < 0 ? next.length : hit + 1; r = hit < 0 ? next[next.length - 1] : next[hit]; }
  }
  const known = brand ? (r.unplaced ?? []).filter((p) => p.status === 'active').slice(0, 3).map((p) => rowAddress(p.address || p.region)) : [];
  if (!r.items.length) {
    if (!brand) { chatStore.add(chatId, bot({ text: t('place.none') })); return; }
    // Қалада бар, бірақ нақты нүктесі белгісіз филиал болса, мекенжайы айтылады.
    chatStore.add(chatId, bot({ text: known.length ? t('place.noPoint', { b: brand, a: known.join('; ') }) : `${t('place.noBrand', { b: brand, r: radii[active] })}${into ? '' : ` ${t('place.others')}`}` }));
    if (!known.length && !into) await nearby(chatId, lat, lon, START_KM, { kind }, true);
    return;
  }
  // Радиус ауысса, сол хабарламаның өзі жаңарады: чатқа бірдей карталар тізіле бермейді.
  const put = (p: Partial<Message>) => (into ? chatStore.patch(chatId, into, p) : chatStore.add(chatId, bot(p)));
  const placeDetails = r.items.map((p) => toPlaceDetail(p));
  const total = Math.max(r.count, r.items.length);
  placesStore.set(placeDetails);
  put({
    placeDetails,
    places: {
      title: brand ? t('place.withinBrand', { r: radii[active], n: total, b: brand }) : t(HEADS[kind], { r: radii[active], n: total }),
      radii: radii.map((k) => t('place.km', { n: k })), active, total, kind, about: brand && about, brand, km: radii[active], me: { lat, lon },
      note: known.length ? t('place.alsoAt', { a: known.join('; ') }) : undefined,
      items: r.items.map((p) => toPlaceItem(p, new Date(), !!brand)), openLabel: t(total > r.items.length ? 'place.openAll' : 'place.open'),
    },
  });
  if (into) return;
  // «Екіншісі туралы айт» сияқты жалғас сұрақ түсінікті болуы үшін.
  chatStore.remember(chatId, t('plus.locSent'), r.items.map((p, i) => `${i + 1}. ${p.title} (${p.address})`).join('; '));
}

type Loc = { lat: number; lon: number };
let lastLoc: Loc | null = null;
const LOC_KEY = 'loc.v1'; // тек осы телефонда: карта келесі ашылғанда бірден сол маңнан басталады
/** Соңғы белгілі орын, күтпей: алдымен осы сеанстағысы, сосын телефонда сақталғаны. */
export async function knownLocation(): Promise<Loc | null> {
  if (lastLoc) return lastLoc;
  try { const s = await AsyncStorage.getItem(LOC_KEY); return s ? (JSON.parse(s) as Loc) : null; } catch { return null; }
}

// Қала орналасу бойынша бір рет анықталып, сақталады. Профильде қолмен таңдалған қала ауыстырылмайды.
function rememberCity(loc: { lat: number; lon: number }) {
  if (prefsStore.get().area) return;
  Location.reverseGeocodeAsync({ latitude: loc.lat, longitude: loc.lon })
    .then((r) => { const city = matchCity(r[0]?.city ?? '') ?? matchCity(r[0]?.region ?? '') ?? r[0]?.city; if (city) prefsStore.set({ city }); })
    .catch(() => {});
}

// «+» мәзіріндегі «Орнымды жіберу»: жазылған сұрақ болса сонымен, болмаса жақын орындар.
export async function sendLocation(question: string) {
  const chatId = chatStore.ensure(question || t('plus.locSent'));
  if (chatStore.get().busy[chatId]) return;
  chatStore.add(chatId, { id: uid(), role: 'user', text: question ? `📍 ${question}` : `📍 ${t('plus.locSent')}` });
  await shareLocation(chatId, question || undefined);
}

/** fresh: «менің орным» батырмасы — ескі орын емес, дәл қазіргісі. */
/** Рұқсат сұрамай-ақ бұрын сақталған немесе рұқсат берілген соңғы координатты қайтарады (чатқа ең жақын орынды көрсету үшін). */
async function silentKnownLocation(): Promise<{ lat: number; lon: number } | null> {
  if (lastLoc) return lastLoc;
  try {
    const raw = await AsyncStorage.getItem(LOC_KEY);
    if (raw) {
      const p = JSON.parse(raw);
      if (typeof p?.lat === 'number' && typeof p?.lon === 'number') {
        lastLoc = { lat: p.lat, lon: p.lon };
        return lastLoc;
      }
    }
  } catch { /* кэш оқылмаса */ }
  try {
    const perm = await Location.getForegroundPermissionsAsync();
    if (perm.status !== 'granted') return null;
    const pos = await Location.getLastKnownPositionAsync({ maxAge: 600000 });
    if (pos?.coords) {
      lastLoc = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      AsyncStorage.setItem(LOC_KEY, JSON.stringify(lastLoc)).catch(() => {});
      return lastLoc;
    }
  } catch { /* веб не GPS қолжетімсіз */ }
  return null;
}

export async function currentLocation(fresh = false): Promise<{ lat: number; lon: number } | null> {
  const perm = await Location.requestForegroundPermissionsAsync();
  if (perm.status !== 'granted') return null;
  const pos = (fresh ? null : await Location.getLastKnownPositionAsync({ maxAge: 120000 })) ?? (await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }));
  lastLoc = { lat: pos.coords.latitude, lon: pos.coords.longitude };
  AsyncStorage.setItem(LOC_KEY, JSON.stringify(lastLoc)).catch(() => {});
  rememberCity(lastLoc);
  return lastLoc;
}

export async function shareLocation(chatId: string, question?: string) {
  chatStore.setBusy(chatId, t('step.placesRun'), 'places');
  try {
    const loc = await currentLocation().catch(() => undefined);
    // Орналасу анықталмаса — сервер қатесі емес: қайта бөлісу не қала таңдау ұсынылады.
    if (loc === undefined) { chatStore.add(chatId, bot({ text: t('map.nofix'), ask: true, question })); return; }
    if (!loc) { chatStore.add(chatId, bot({ text: t('place.noLoc') })); return; }
    // «Жақын кафелер» сияқты сұрақ — карта; басқасы — агентке орналасумен қайта жіберіледі.
    if (!question || asksNearby(question)) {
      const about = aboutOf(chatId, question);
      await nearby(chatId, loc.lat, loc.lon, START_KM, { kind: kindOf(about), about: about || undefined }, true);
    }
    else { chatStore.setBusy(chatId, null); await ask(question, undefined, { ...loc, silent: true }); }
  } catch {
    chatStore.add(chatId, bot({ state: { kind: 'error' } }));
  } finally {
    chatStore.setBusy(chatId, null);
  }
}

export async function radius(chatId: string, m: Message, i: number) {
  chatStore.setBusy(chatId, t('step.placesRun'), 'places');
  const loc = lastLoc ?? m.places?.me ?? (await currentLocation().catch(() => null));
  if (!loc) { chatStore.setBusy(chatId, null); return; }
  try { await nearby(chatId, loc.lat, loc.lon, radiiOf(m.places?.brand)[i], { kind: m.places?.kind ?? 'visit', about: m.places?.about }, false, m.id); } catch { /* радиус ауыстыру сәтсіз — ескі нәтиже қалады */ }
  chatStore.setBusy(chatId, null);
}
