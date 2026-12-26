import * as Location from 'expo-location';
import { api, askAgent, AgentItem, AgentUnavailable, DailyLimit } from '../api/client';
import { toCardModel } from '../components/cardModel';
import { toPlaceDetail, toPlaceItem } from '../places/mapPlaces';
import { placesStore } from '../places/store';
import { getLang, t } from '../i18n';
import { chatStore, uid } from './store';
import { installId } from './installId';
import type { Message } from './types';
import { prefsStore } from '../prefs';
import { searchOffline } from '../offline';
import { matchCity } from '../places/cities';
import { branchParts, metres } from '../places/address';

export type Photo = { uri: string; base64?: string; mime?: string };
// id — экранда ұшып бара жатқан көпіршіктің хабарламасы; replace — осы хабарлама өзгертілді.
type Extra = { lat?: number; lon?: number; city?: string; silent?: boolean; id?: string; replace?: string };

const NEARBY = /жақын|маңай|рядом|ближайш|near/i;
const RADII = [1, 2, 5];
const running = new Map<string, AbortController>();
const bot = (m: Partial<Message>): Message => ({ id: uid(), role: 'assistant', text: '', ...m });

// Нәтижелер: біреу болса — толық карточка, көп болса — таңдау тізімі.
function results(items: AgentItem[]): Partial<Message> {
  if (items.length === 1) return { card: toCardModel(items[0]) };
  return items.length ? { choices: items } : {};
}

async function classic(chatId: string, q: string, photo?: Photo) {
  if (photo) { chatStore.add(chatId, bot({ text: t('plus.noPhoto') })); return; }
  const r = await api.search(q);
  if (r.items.length) {
    chatStore.add(chatId, bot({ ...results(r.items), text: r.items.length > 1 ? t('chat.pick', { n: r.items.length }) : '' }));
    chatStore.remember(chatId, q, r.items.slice(0, 5).map((i) => i.title).join(', '));
  } else {
    chatStore.add(chatId, bot(/^\d{8,14}$/.test(q) ? { state: { kind: 'nodb', q } } : { text: t('chat.notFound') }));
  }
}

export async function ask(raw: string, photo?: Photo, extra: Extra = {}) {
  const q = raw.trim();
  if (!q && !photo) return;
  const chatId = chatStore.ensure(q || t('chat.photo'));
  if (chatStore.get().busy[chatId]) return;
  await prefsStore.ready();
  // Бот «қай қала?» деп сұрағанда жазылған қала есте қалады.
  const asked = chatStore.get().chats.find((c) => c.id === chatId)?.messages.slice(-1)[0]?.cities;
  const typed = matchCity(q);
  if (asked && typed) prefsStore.set({ city: typed });
  if (!extra.silent) {
    const mine: Message = { id: extra.id ?? uid(), role: 'user', text: q, photos: photo ? [photo.uri] : undefined };
    if (extra.replace) chatStore.replaceFrom(chatId, extra.replace, mine); else chatStore.add(chatId, mine);
  }
  if (q && !photo && NEARBY.test(q) && extra.lat === undefined) {
    // Рұқсат бұрын берілген болса — қайта сұрамай, бірден көрсетеміз.
    const granted = await Location.getForegroundPermissionsAsync().then((p) => p.status === 'granted').catch(() => false);
    if (granted) { await shareLocation(chatId, q); return; }
    // Қала белгілі болса, агент сол қала бойынша жауап береді; әйтпесе орналасу не қала сұралады.
    if (!prefsStore.get().city) { chatStore.add(chatId, bot({ text: t('place.askText'), ask: true, question: q })); return; }
  }
  const stopper = new AbortController();
  running.set(chatId, stopper);
  chatStore.setBusy(chatId, t(photo ? 'step.photoRun' : 'step.think'));
  // Жауап келе бастағанда бірден көрсетіледі, соңында карточкалармен толықтырылады.
  let draft: string | null = null;
  const show = (p: Partial<Message>) => {
    if (stopper.signal.aborted) return;
    if (draft) { chatStore.patch(chatId, draft, p); return; }
    const m = bot({ ...p, streaming: true });
    draft = m.id;
    chatStore.add(chatId, m);
  };
  const STEPS = { search: 'step.searchRun', web: 'step.web', places: 'step.placesRun', think: 'step.think' } as const;
  const handlers = {
    onDelta: (html: string) => { show({ html }); if (!stopper.signal.aborted) chatStore.setBusy(chatId, t('chat.writing')); },
    onStatus: (step: string) => { if (!stopper.signal.aborted) chatStore.setBusy(chatId, t(STEPS[step as keyof typeof STEPS] ?? 'step.think')); },
    // Мекемелер тізімі мәтіннен бұрын келеді: соңында бет өзгеріп кетпейді.
    onItems: (items: AgentItem[]) => show(results(items)),
    // Атауды пайдаланушы өзі өзгертпеген болса ғана ауыстырамыз.
    onTitle: (title: string, icon?: string) => { if (chatStore.get().chats.find((c) => c.id === chatId)?.title === autoTitle) chatStore.name(chatId, title, icon); },
  };
  const before = chatStore.get().chats.find((c) => c.id === chatId);
  const autoTitle = before?.title;
  try {
    const chat = chatStore.get().chats.find((c) => c.id === chatId);
    const r = await askAgent({
      text: q, lang: getLang() === 'ru' ? 'ru' : 'kz', history: (chat?.memory ?? []).map(({ role, text }) => ({ role, text })), want_title: !chat?.memory.length,
      lat: extra.lat, lon: extra.lon, city: extra.city || prefsStore.get().city || undefined, image_b64: photo?.base64, image_mime: photo?.mime,
    }, await installId(), stopper.signal, handlers);
    if (stopper.signal.aborted) return;
    const answer: Partial<Message> = {
      // Алдын ала шыққан тізім соңғы жауапқа қайшы болса, алынып тасталады.
      text: r.text, html: r.html, streaming: false, card: undefined, choices: undefined, ...results(r.items), links: r.html ? undefined : r.links.length ? r.links : undefined,
      cities: r.needs_city || undefined, ask: r.needs_location && extra.lat === undefined && !prefsStore.get().city ? true : undefined,
      question: r.needs_city || r.needs_location ? q : undefined,
    };
    if (draft) chatStore.patch(chatId, draft, answer); else chatStore.add(chatId, bot(answer));
    chatStore.remember(chatId, q || t('chat.photo'), r.memory);
  } catch (e) {
    if (stopper.signal.aborted) return;
    if (draft) chatStore.drop(chatId, (m) => m.id === draft);
    try {
      if (e instanceof DailyLimit) chatStore.add(chatId, bot({ text: t('chat.limit') }));
      else if (e instanceof AgentUnavailable) await classic(chatId, q, photo);
      else throw e instanceof Error && /network|fetch|connect|unable|timeout/i.test(e.message) ? new TypeError(e.message) : e;
    } catch (err) {
      const local = err instanceof TypeError && !photo ? await searchOffline(q) : null;
      if (local?.length) { chatStore.add(chatId, bot({ text: t('chat.offline'), ...results(local) })); return; }
      chatStore.add(chatId, bot({ state: { kind: err instanceof TypeError ? 'failed' : 'error' } }));
    }
  } finally {
    if (running.get(chatId) === stopper) { running.delete(chatId); chatStore.setBusy(chatId, null); }
  }
}

export function stop(chatId: string) {
  running.get(chatId)?.abort();
  // Жазылып үлгерген бөлігі қалады.
  chatStore.get().chats.find((c) => c.id === chatId)?.messages.filter((m) => m.streaming).forEach((m) => chatStore.patch(chatId, m.id, { streaming: false }));
  running.delete(chatId);
  chatStore.setBusy(chatId, null);
}

export function retry(chatId: string) {
  const chat = chatStore.get().chats.find((c) => c.id === chatId);
  const last = chat?.messages.filter((m) => m.role === 'user').pop();
  if (!last) return;
  chatStore.drop(chatId, (m) => !!m.state);
  ask(last.text, undefined, { silent: true });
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
  return true;
}

// Сұрақта не ізделгені: кафе сұраса, дүкен мен өндіріс шықпайды.
type Kind = 'eat' | 'shop' | 'visit';
const kindOf = (q?: string): Kind =>
  /кафе|мейрамхана|асхана|тамақ|ресторан|столов|поесть|покушать|донер|бургер|пицц|cafe|restaurant/i.test(q ?? '') ? 'eat' : /дүкен|маркет|магазин|shop|store/i.test(q ?? '') ? 'shop' : 'visit';
const HEADS = { eat: 'place.withinEat', shop: 'place.withinShop', visit: 'place.within' } as const;

/** wider — бұл радиуста ештеңе жоқ болса, келесі радиус өзі қаралады (пайдаланушы радиусты өзі таңдамаған кезде). */
async function nearby(chatId: string, lat: number, lon: number, start: number, kind: Kind, wider: boolean, into?: string) {
  let active = start;
  let r = await api.places(lat, lon, RADII[active], 3, kind);
  while (!r.items.length && wider && active < RADII.length - 1) r = await api.places(lat, lon, RADII[++active], 3, kind);
  lastKind = kind;
  if (!r.items.length) { chatStore.add(chatId, bot({ text: t('place.none') })); return; }
  // Радиус ауысса, сол хабарламаның өзі жаңарады: чатқа бірдей карталар тізіле бермейді.
  const put = (p: Partial<Message>) => (into ? chatStore.patch(chatId, into, p) : chatStore.add(chatId, bot(p)));
  const placeDetails = r.items.map((p) => toPlaceDetail(p));
  const total = Math.max(r.count, r.items.length);
  placesStore.set(placeDetails);
  put({
    placeDetails,
    places: {
      title: t(HEADS[kind], { r: RADII[active], n: total }), radii: RADII.map((k) => t('place.km', { n: k })), active, total, kind, me: { lat, lon },
      items: r.items.map((p) => toPlaceItem(p)), openLabel: t(total > r.items.length ? 'place.openAll' : 'place.open'),
    },
  });
  if (into) return;
  // «Екіншісі туралы айт» сияқты жалғас сұрақ түсінікті болуы үшін.
  chatStore.remember(chatId, t('plus.locSent'), r.items.map((p, i) => `${i + 1}. ${p.title} (${p.address})`).join('; '));
}
let lastKind: Kind = 'visit';

let lastLoc: { lat: number; lon: number } | null = null;

// Қала орналасу бойынша бір рет анықталып, сақталады.
function rememberCity(loc: { lat: number; lon: number }) {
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
export async function currentLocation(fresh = false): Promise<{ lat: number; lon: number } | null> {
  const perm = await Location.requestForegroundPermissionsAsync();
  if (perm.status !== 'granted') return null;
  const pos = (fresh ? null : await Location.getLastKnownPositionAsync({ maxAge: 120000 })) ?? (await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }));
  lastLoc = { lat: pos.coords.latitude, lon: pos.coords.longitude };
  rememberCity(lastLoc);
  return lastLoc;
}

export async function shareLocation(chatId: string, question?: string) {
  chatStore.setBusy(chatId, t('step.placesRun'));
  try {
    const loc = await currentLocation().catch(() => undefined);
    // Орналасу анықталмаса — сервер қатесі емес: қайта бөлісу не қала таңдау ұсынылады.
    if (loc === undefined) { chatStore.add(chatId, bot({ text: t('map.nofix'), ask: true, question })); return; }
    if (!loc) { chatStore.add(chatId, bot({ text: t('place.noLoc') })); return; }
    // «Жақын кафелер» сияқты сұрақ — карта; басқасы — агентке орналасумен қайта жіберіледі.
    if (!question || NEARBY.test(question)) await nearby(chatId, loc.lat, loc.lon, 1, kindOf(question), true);
    else { chatStore.setBusy(chatId, null); await ask(question, undefined, { ...loc, silent: true }); }
  } catch {
    chatStore.add(chatId, bot({ state: { kind: 'error' } }));
  } finally {
    chatStore.setBusy(chatId, null);
  }
}

export async function radius(chatId: string, m: Message, i: number) {
  chatStore.setBusy(chatId, t('step.placesRun'));
  const loc = lastLoc ?? m.places?.me ?? (await currentLocation().catch(() => null));
  if (!loc) { chatStore.setBusy(chatId, null); return; }
  try { await nearby(chatId, loc.lat, loc.lon, i, m.places?.kind ?? lastKind, false, m.id); } catch { /* радиус ауыстыру сәтсіз — ескі нәтиже қалады */ }
  chatStore.setBusy(chatId, null);
}
