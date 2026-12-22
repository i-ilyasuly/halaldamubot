import * as Location from 'expo-location';
import { api, askAgent, AgentItem, AgentUnavailable, DailyLimit } from '../api/client';
import { toCardModel } from '../components/cardModel';
import { toPlaceDetail, toPlaceItem } from '../places/mapPlaces';
import { placesStore } from '../places/store';
import { getLang, t } from '../i18n';
import { chatStore, uid } from './store';
import { installId } from './installId';
import type { Message } from './types';

export type Photo = { uri: string; base64?: string; mime?: string };
type Extra = { lat?: number; lon?: number; city?: string; silent?: boolean };

const NEARBY = /жақын|маңай|рядом|ближайш|near/i;
const RADII = [1, 2, 5];
const running = new Map<string, AbortController>();
const bot = (m: Partial<Message>): Message => ({ id: uid(), role: 'assistant', text: '', ...m });

// Нәтижелер: біреу болса — толық карточка, көп болса — таңдау тізімі.
function results(items: AgentItem[]): Partial<Message> {
  if (items.length === 1) return { card: toCardModel(items[0]) };
  return items.length ? { choices: items.slice(0, 10) } : {};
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
  if (!extra.silent) chatStore.add(chatId, { id: uid(), role: 'user', text: q, photos: photo ? [photo.uri] : undefined });
  if (q && !photo && NEARBY.test(q) && extra.lat === undefined) {
    chatStore.add(chatId, bot({ text: t('place.askText'), ask: true, question: q }));
    return;
  }
  const stopper = new AbortController();
  running.set(chatId, stopper);
  chatStore.setBusy(chatId, t(photo ? 'step.photoRun' : 'step.searchRun'));
  // Жауап келе бастағанда бірден көрсетіледі, соңында карточкалармен толықтырылады.
  let draft: string | null = null;
  const onDelta = (html: string) => {
    if (stopper.signal.aborted) return;
    if (draft) { chatStore.patch(chatId, draft, { html }); return; }
    const m = bot({ html, streaming: true });
    draft = m.id;
    chatStore.add(chatId, m);
    chatStore.setBusy(chatId, t('chat.writing'));
  };
  try {
    const chat = chatStore.get().chats.find((c) => c.id === chatId);
    const r = await askAgent({
      text: q, lang: getLang() === 'ru' ? 'ru' : 'kz', history: chat?.memory ?? [],
      lat: extra.lat, lon: extra.lon, city: extra.city, image_b64: photo?.base64, image_mime: photo?.mime,
    }, await installId(), stopper.signal, onDelta);
    if (stopper.signal.aborted) return;
    const answer: Partial<Message> = {
      text: r.text, html: r.html, streaming: false, ...results(r.items), links: r.html ? undefined : r.links.length ? r.links : undefined,
      cities: r.needs_city || undefined, ask: r.needs_location && extra.lat === undefined ? true : undefined,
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
      else throw e;
    } catch (err) {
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
  chatStore.add(chatId, { id: uid(), role: 'user', text: item.title }, bot({ card: toCardModel(item) }));
  chatStore.remember(chatId, item.title, `${item.title} [${item.id}]`);
}

async function nearby(chatId: string, lat: number, lon: number, active: number) {
  const r = await api.places(lat, lon, RADII[active], 3);
  if (!r.items.length) { chatStore.add(chatId, bot({ text: t('place.none') })); return; }
  const placeDetails = r.items.map((p) => toPlaceDetail(p));
  placesStore.set(placeDetails);
  chatStore.add(chatId, bot({
    placeDetails,
    places: { title: t('place.found', { n: r.items.length }), radii: RADII.map((k) => t('place.km', { n: k })), active, items: r.items.map((p) => toPlaceItem(p)), openLabel: t('place.open') },
  }));
}

let lastLoc: { lat: number; lon: number } | null = null;

export async function currentLocation(): Promise<{ lat: number; lon: number } | null> {
  const perm = await Location.requestForegroundPermissionsAsync();
  if (perm.status !== 'granted') return null;
  const pos = (await Location.getLastKnownPositionAsync({ maxAge: 120000 })) ?? (await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }));
  lastLoc = { lat: pos.coords.latitude, lon: pos.coords.longitude };
  return lastLoc;
}

export async function shareLocation(chatId: string, question?: string) {
  chatStore.setBusy(chatId, t('step.placesRun'));
  try {
    const loc = await currentLocation();
    if (!loc) { chatStore.add(chatId, bot({ text: t('place.noLoc') })); return; }
    // «Жақын кафелер» сияқты сұрақ — карта; басқасы — агентке орналасумен қайта жіберіледі.
    if (!question || NEARBY.test(question)) await nearby(chatId, loc.lat, loc.lon, 1);
    else { chatStore.setBusy(chatId, null); await ask(question, undefined, { ...loc, silent: true }); }
  } catch {
    chatStore.add(chatId, bot({ state: { kind: 'error' } }));
  } finally {
    chatStore.setBusy(chatId, null);
  }
}

export async function radius(chatId: string, i: number) {
  if (!lastLoc) return;
  chatStore.setBusy(chatId, t('step.placesRun'));
  try { await nearby(chatId, lastLoc.lat, lastLoc.lon, i); } catch { /* радиус ауыстыру сәтсіз — ескі нәтиже қалады */ }
  chatStore.setBusy(chatId, null);
}
