import { useCallback, useLayoutEffect, useRef, useState } from 'react';
import type { LayoutChangeEvent, NativeScrollEvent, NativeSyntheticEvent, ScrollView } from 'react-native';
import { cancelAnimation, scrollTo, useAnimatedReaction, useAnimatedRef, useSharedValue, withDelay, withSpring } from 'react-native-reanimated';
import type { TurnLayout } from '../components/ChatThread';
import { RISE } from './SendFlight';
import type { Turn } from './turns';

// Чаттың сырғу ережесі (Патша, 2026-12-24):
//  1) тарихтан ашылған чат соңғы сұрақ пен жауаптың басынан көрінеді;
//  2) жаңа сұрақ экранның басына көтеріледі де, жауап қанша ұзарса да сол жерде қалады. Өздігінен төмен түсу жоқ.
type Opts = {
  chatId: string; turn?: Turn; busy: boolean;
  opened: number;    // чат тарихтан ашылған сайын өседі
  head: number;      // бірінші хабарламаның үстіндегі бос орын (жоғарғы түймелер)
  room: number;      // түймелер мен жазу жолағының арасындағы биіктік (пернетақтасыз)
  under: number;     // мәтін жазу жолағының астына да кіреді: төменгі жағындағы жабылған биіктік
  wait: () => number; // жаңа сұрақ көтерілгенше кідіріс, мс (көпіршікпен бірге қозғалуы үшін)
};

/** Жауаптың соңы мен жазу жолағының арасы, dp: соңғы түймелер солатын аймаққа түспейді. */
export const TAIL = 26;

/** Экранның жартысынан ұзын сұрақтың басы кесіледі: жауаптың басы да көрінуі керек. */
export const overlong = (height: number, room: number) => Math.max(0, Math.round(height - room * 0.45));

export function useTurnScroll({ chatId, turn, busy, opened, head, room, under, wait }: Opts) {
  const ref = useAnimatedRef<ScrollView>();
  const pos = useSharedValue(0);
  const gliding = useSharedValue(false);
  const [away, setAway] = useState(false);
  const [extra, setExtra] = useState<{ id: string; h: number }>({ id: '', h: 0 }); // соңғы сұраққа қосымша биіктік
  const [ready, setReady] = useState(opened);
  const s = useRef({ y: 0, view: 0, id: '', full: 0, top: -1, first: -1, end: 0, quiet: 0, goal: null as null | 'jump' | 'glide' }).current;
  const id = turn?.id ?? '';

  useAnimatedReaction(() => (gliding.get() ? pos.get() : null), (v) => { if (v !== null) scrollTo(ref, 0, v, false); });

  const bottom = () => head + s.top + s.end;
  const check = () => {
    if (s.top < 0 || Date.now() < s.quiet) return;
    setAway(bottom() - (s.y + s.view) > 48);
  };
  const glide = (to: number, delay = 0) => {
    s.quiet = Date.now() + delay + 450;
    setAway(false);
    setTimeout(check, delay + 500);
    pos.set(s.y);
    gliding.set(true);
    pos.set(withDelay(delay, withSpring(Math.max(0, to), RISE, () => { 'worklet'; gliding.set(false); })));
  };
  const settle = () => {
    if (!s.goal || s.id !== id || s.top < 0 || s.first < 0) return;
    const how = s.goal;
    s.goal = null;
    const cut = overlong(s.first, room);
    if (cut) setExtra({ id, h: cut });
    if (how === 'glide') { glide(s.top + cut, wait()); return; }
    ref.current?.scrollTo({ y: s.top + cut, animated: false });
    s.y = s.top + cut;
    setReady(opened);
    setTimeout(check, 50);
  };

  // Жаңа сұрақ не ашылған чат: орны белгілі болғанда (onLayout) сонда барамыз.
  const was = useRef({ opened, id }).current;
  useLayoutEffect(() => {
    if (!id) { setReady(opened); was.opened = opened; was.id = id; s.id = ''; return; }
    const open = was.opened !== opened;
    if (!open && was.id === id) return;
    was.opened = opened; was.id = id;
    if (s.id !== id) { s.id = id; s.top = -1; s.first = -1; s.end = 0; }
    s.goal = open ? 'jump' : 'glide';
    settle();
  }, [opened, id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Сол сұраққа жалғас жауап (орын жіберу, қала таңдау, радиус): жаңа жауаптың басы көрінбей қалса ғана сырғимыз.
  const items = turn?.items.length ?? 0;
  useLayoutEffect(() => {
    if (!busy || items < 2 || s.top < 0 || s.goal) return;
    const start = head + s.top + s.end;
    if (start - s.y <= s.view * 0.55) return;
    setExtra({ id, h: s.end + s.view * 0.5 - room });
    glide(start - s.view * 0.55);
  }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps

  const layout: TurnLayout = {
    onTurn: (t, y) => { if (t === s.id) { s.top = y; settle(); check(); } },
    onHead: (t, h) => { if (t === s.id) { s.first = h; settle(); } },
    onEnd: (t, y) => { if (t === s.id) { s.end = y; check(); } },
  };
  const seen = () => {
    const h = s.full - under, lost = s.view - h;
    const atEnd = s.top >= 0 && bottom() - (s.y + s.view) <= 48;
    s.view = h;
    // Пернетақта шыққанда: ұзын жауаптың соңын оқып отырса, сол соңы көрініп қалады. Сұрағы көрініп тұрса, ештеңе қозғалмайды.
    if (lost > 100 && atEnd && s.y > s.top + s.first) ref.current?.scrollTo({ y: Math.max(0, bottom() - h + TAIL), animated: true });
    check();
  };
  useLayoutEffect(() => { if (s.full) seen(); }, [under]); // eslint-disable-line react-hooks/exhaustive-deps
  const stop = useCallback(() => { gliding.set(false); cancelAnimation(pos); s.quiet = 0; }, [gliding, pos, s]);
  const toEnd = () => { stop(); ref.current?.scrollTo({ y: Math.max(0, bottom() - s.view + TAIL), animated: true }); };

  return {
    ref, away, layout, stop, toEnd,
    room: room + (extra.id === id ? Math.max(0, extra.h) : 0),
    hidden: ready !== opened, // ашылған чат орнына келгенше көрінбейді: басы жылт етпейді
    onScroll: (e: NativeSyntheticEvent<NativeScrollEvent>) => { s.y = e.nativeEvent.contentOffset.y; s.full = e.nativeEvent.layoutMeasurement.height; s.view = s.full - under; check(); },
    onView: (e: LayoutChangeEvent) => { s.full = e.nativeEvent.layout.height; seen(); },
  };
}
