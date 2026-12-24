import type { Message } from './types';

/** Бір сұрақ және соның жауаптары. */
export type Turn = { id: string; items: Message[] };

export function toTurns(messages: Message[]): Turn[] {
  const out: Turn[] = [];
  for (const m of messages) {
    if (m.role === 'user' || !out.length) out.push({ id: m.id, items: [m] });
    else out[out.length - 1].items.push(m);
  }
  return out;
}
