import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import type { Chat, Message } from './types';

// Чаттар тек осы телефонда сақталады.
const KEY = 'chats.v1';
const MAX_CHATS = 100;
const MAX_MESSAGES = 200;

type State = {
  ready: boolean;
  chats: Chat[];
  currentId: string | null;      // null — бос жаңа чат
  view: 'chat' | 'history';      // чат табын қайта басқанда ауысады
  busy: Record<string, string>;  // chatId -> жүктелу жазуы
};
let state: State = { ready: false, chats: [], currentId: null, view: 'chat', busy: {} };
const subs = new Set<() => void>();
let loading = false;
let timer: ReturnType<typeof setTimeout> | null = null;

export const uid = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;

function set(patch: Partial<State>) {
  state = { ...state, ...patch };
  subs.forEach((f) => f());
}
function persist() {
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => { AsyncStorage.setItem(KEY, JSON.stringify(state.chats)).catch(() => {}); }, 300);
}
function load() {
  if (loading) return;
  loading = true;
  AsyncStorage.getItem(KEY)
    .then((s) => {
      const old: Chat[] = s ? JSON.parse(s) : [];
      set({ ready: true, chats: [...state.chats, ...old.filter((o) => !state.chats.some((n) => n.id === o.id))] });
    })
    .catch(() => set({ ready: true }));
}
function edit(id: string, f: (c: Chat) => Chat) {
  set({ chats: state.chats.map((c) => (c.id === id ? f(c) : c)) });
  persist();
}

export const chatStore = {
  get: () => state,
  subscribe: (f: () => void) => { load(); subs.add(f); return () => { subs.delete(f); }; },
  setView: (view: State['view']) => set({ view }),
  toggleView: () => set({ view: state.view === 'chat' ? 'history' : 'chat' }),
  newChat: () => set({ currentId: null, view: 'chat' }),
  open: (id: string) => set({ currentId: id, view: 'chat' }),
  // Ағымдағы чат жоқ болса, алғашқы хабарлама атауымен ашылады.
  ensure: (title: string): string => {
    if (state.currentId && state.chats.some((c) => c.id === state.currentId)) return state.currentId;
    const chat: Chat = { id: uid(), title: title.slice(0, 60), updatedAt: Date.now(), messages: [], memory: [] };
    set({ chats: [chat, ...state.chats].slice(0, MAX_CHATS), currentId: chat.id });
    persist();
    return chat.id;
  },
  add: (id: string, ...m: Message[]) => edit(id, (c) => ({ ...c, updatedAt: Date.now(), messages: [...c.messages, ...m].slice(-MAX_MESSAGES) })),
  patch: (id: string, msgId: string, p: Partial<Message>) => edit(id, (c) => ({ ...c, messages: c.messages.map((m) => (m.id === msgId ? { ...m, ...p } : m)) })),
  drop: (id: string, pred: (m: Message) => boolean) => edit(id, (c) => ({ ...c, messages: c.messages.filter((m) => !pred(m)) })),
  remember: (id: string, user: string, model: string) =>
    edit(id, (c) => ({ ...c, memory: [...c.memory, { role: 'user' as const, text: user }, { role: 'model' as const, text: model }].slice(-12) })),
  setBusy: (id: string, label: string | null) => {
    const busy = { ...state.busy };
    if (label) busy[id] = label; else delete busy[id];
    set({ busy });
  },
  rename: (id: string, title: string) => edit(id, (c) => ({ ...c, title: title.trim().slice(0, 60) || c.title })),
  togglePin: (id: string) => edit(id, (c) => ({ ...c, pinned: !c.pinned })),
  clear: () => set({ chats: [], currentId: null, view: 'chat', busy: {} }),
  remove: (id: string) => {
    set({ chats: state.chats.filter((c) => c.id !== id), currentId: state.currentId === id ? null : state.currentId });
    persist();
  },
};
export const useChats = () => useSyncExternalStore(chatStore.subscribe, chatStore.get, chatStore.get);
export const sortChats = (list: Chat[]) => [...list].sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned) || b.updatedAt - a.updatedAt);
