import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { splitTitle } from './topics';
import type { Chat, Message } from './types';
import type { ThinkKind } from '../theme/glyphs';

export type BusyStep = { id: number; label: string; icon: ThinkKind };
export type BusyState = { label: string; icon: ThinkKind; history: BusyStep[] };

let busyStepSeq = 1;

// Чаттар тек осы телефонда, әр аккаунтқа бөлек сақталады.
const MAX_CHATS = 60;
const MAX_MESSAGES = 200;
const KEEP_PLACE_DETAILS_CHATS = 5;

type State = {
  ready: boolean;
  chats: Chat[];
  currentId: string | null;          // null — бос жаңа чат
  view: 'chat' | 'history';          // чат табын қайта басқанда ауысады
  busy: Record<string, BusyState>;   // chatId -> жүктелу жазуы мен иконкасы
  opened: number;                    // тарихтан чат ашылған сайын өседі: чат соңғы сұрақтан бастап көрсетіледі
};
let state: State = { ready: false, chats: [], currentId: null, view: 'chat', busy: {}, opened: 0 };
const subs = new Set<() => void>();
let accountKey: string | null = null;
let loadGen = 0;
let loadedKey: string | null = null;
let timer: ReturnType<typeof setTimeout> | null = null;

export const uid = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;

function set(patch: Partial<State>) {
  state = { ...state, ...patch };
  subs.forEach((f) => f());
}
function serializeChats(chats: Chat[]): string {
  // Android AsyncStorage 6 МБ шегінен аспау үшін ескі чаттардағы ауыр placeDetails өрісі сақталмайды.
  const slim = chats.slice(0, MAX_CHATS).map((c, idx) => ({
    ...c,
    messages: c.messages.slice(-MAX_MESSAGES).map((m) => {
      const next: Message = m.streaming ? { ...m, streaming: false } : m;
      if (idx >= KEEP_PLACE_DETAILS_CHATS && next.placeDetails) {
        const { placeDetails: _drop, ...rest } = next;
        return rest;
      }
      return next;
    }),
  }));
  return JSON.stringify(slim);
}
function flushPersist() {
  if (!timer) return;
  clearTimeout(timer);
  timer = null;
  if (accountKey) AsyncStorage.setItem(accountKey, serializeChats(state.chats)).catch(() => {});
}
function persist() {
  if (!accountKey) return;
  const k = accountKey;
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => {
    timer = null;
    if (accountKey === k) AsyncStorage.setItem(k, serializeChats(state.chats)).catch(() => {});
  }, 300);
}
function load() {
  const k = accountKey;
  if (!k) {
    if (!state.ready) set({ ready: true });
    return;
  }
  if (loadedKey === k) return;
  loadedKey = k;
  const gen = ++loadGen;
  AsyncStorage.getItem(k)
    .then((s) => {
      if (gen !== loadGen || accountKey !== k) return;
      const old: Chat[] = s ? JSON.parse(s) : [];
      // Бұрын сақталған жауаптардағы «ҚМДБ-ға сұрау» мен «Қоспа туралы» жұбы да алынады (Патша, 2026-12-24).
      for (const c of old) if (!c.icon) Object.assign(c, splitTitle(c.title)); // эмодзи → иконка (Патша, 2026-12-26)
      for (const c of old) for (const m of c.messages) if (m.card?.buttons && m.card.buttons.length > 1) delete m.card.buttons;
      set({ ready: true, chats: [...state.chats, ...old.filter((o) => !state.chats.some((n) => n.id === o.id))] });
    })
    .catch(() => { if (gen === loadGen) set({ ready: true }); });
}
function edit(id: string, f: (c: Chat) => Chat) {
  set({ chats: state.chats.map((c) => (c.id === id ? f(c) : c)) });
  persist();
}

export const chatStore = {
  get: () => state,
  setAccount: (userId: string | null) => {
    const nextKey = userId ? `chats.v2.${userId}` : null;
    if (nextKey === accountKey) return;
    flushPersist();
    accountKey = nextKey;
    loadedKey = null;
    loadGen++;
    set({ ready: !nextKey, chats: [], currentId: null, view: 'chat', busy: {}, opened: 0 });
    if (nextKey) load();
  },
  storageKey: () => accountKey,
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
  setView: (view: State['view']) => set({ view }),
  toggleView: () => set({ view: state.view === 'chat' ? 'history' : 'chat' }),
  newChat: () => set({ currentId: null, view: 'chat' }),
  open: (id: string) => set({ currentId: id, view: 'chat', opened: state.opened + 1 }),
  // Ағымдағы чат жоқ болса, алғашқы хабарлама атауымен ашылады.
  ensure: (title: string): string => {
    if (state.currentId && state.chats.some((c) => c.id === state.currentId)) return state.currentId;
    const chat: Chat = { id: uid(), ...splitTitle(title.slice(0, 60)), updatedAt: Date.now(), messages: [], memory: [] };
    set({ chats: [chat, ...state.chats].slice(0, MAX_CHATS), currentId: chat.id });
    persist();
    return chat.id;
  },
  add: (id: string, ...m: Message[]) => edit(id, (c) => ({ ...c, updatedAt: Date.now(), messages: [...c.messages, ...m].slice(-MAX_MESSAGES) })),
  patch: (id: string, msgId: string, p: Partial<Message>) => edit(id, (c) => ({ ...c, messages: c.messages.map((m) => (m.id === msgId ? { ...m, ...p } : m)) })),
  // Өзгертілген сұрақ: ескісі және одан кейінгі жазбалар жаңасымен бір-ақ сәтте ауысады. Агенттің жады да сол жерден қысқарады.
  replaceFrom: (id: string, msgId: string, m: Message) => edit(id, (c) => {
    const i = c.messages.findIndex((x) => x.id === msgId);
    if (i < 0) return { ...c, updatedAt: Date.now(), messages: [...c.messages, m] };
    const gone = c.messages.slice(i).filter((x) => x.role === 'user');
    const old = (x: Chat['memory'][number]) => (x.of ? gone.some((g) => g.id === x.of) : x.role === 'user' && gone.some((g) => g.text === x.text));
    const from = c.memory.findIndex(old);
    return { ...c, updatedAt: Date.now(), messages: [...c.messages.slice(0, i), m], memory: from < 0 ? c.memory : c.memory.slice(0, from) };
  }),
  drop: (id: string, pred: (m: Message) => boolean) => edit(id, (c) => ({ ...c, messages: c.messages.filter((m) => !pred(m)) })),
  remember: (id: string, user: string, model: string) =>
    edit(id, (c) => {
      const of = c.messages.filter((m) => m.role === 'user').pop()?.id;
      return { ...c, memory: [...c.memory, { role: 'user' as const, text: user, of }, { role: 'model' as const, text: model, of }].slice(-12) };
    }),
  setBusy: (id: string, label: string | null, icon: ThinkKind = 'think') => {
    const prev = state.busy[id];
    if (label && prev && prev.label === label && prev.icon === icon) return;
    const busy = { ...state.busy };
    if (label) {
      const nextStep: BusyStep = { id: busyStepSeq++, label, icon };
      const history = [...(prev?.history ?? []), nextStep].slice(-6);
      busy[id] = { label, icon, history };
    } else {
      delete busy[id];
    }
    set({ busy });
  },
  rename: (id: string, title: string) => edit(id, (c) => ({ ...c, title: title.trim().slice(0, 60) || c.title })),
  /** Сервер берген атау мен иконка. */
  name: (id: string, title: string, icon?: string) => edit(id, (c) => { const s = splitTitle(title.slice(0, 60)); return { ...c, title: s.title || c.title, icon: icon || s.icon || c.icon }; }),
  togglePin: (id: string) => edit(id, (c) => ({ ...c, pinned: !c.pinned })),
  clear: () => set({ chats: [], currentId: null, view: 'chat', busy: {} }),
  remove: (id: string) => {
    set({ chats: state.chats.filter((c) => c.id !== id), currentId: state.currentId === id ? null : state.currentId });
    persist();
  },
};
export const useChats = () => useSyncExternalStore(chatStore.subscribe, chatStore.get, chatStore.get);
export const sortChats = (list: Chat[]) => [...list].sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned) || b.updatedAt - a.updatedAt);
