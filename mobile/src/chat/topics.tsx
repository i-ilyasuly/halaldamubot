import React from 'react';
import { Tile } from '../components/Tile';
import type { Tint } from '../theme/tiles';
import { TOPIC_GLYPH, TopicIconName } from '../theme/glyphs';

const has = (n: string | undefined): n is TopicIconName => !!n && Object.prototype.hasOwnProperty.call(TOPIC_GLYPH, n);

const OF: [Tint, string][] = [
  ['red', 'beef drumstick ham map-pin circle-x'],
  ['orange', 'hamburger sandwich pizza croissant cookie carrot cooking-pot barcode package'],
  ['amber', 'cheese egg wheat nut popcorn coffee triangle-alert banknote sparkles'],
  ['green', 'leaf salad store shopping-cart badge-check apple soup utensils shield-check phone'],
  ['teal', 'fish droplet glass-water microscope camera globe syringe plane'],
  ['blue', 'pill milk calendar-clock baby users truck scroll-text shirt'],
  ['violet', 'flask-conical test-tube moon-star book-open hand-heart building-2 hotel scale'],
  ['pink', 'candy cake-slice ice-cream-cone cup-soda paw-print wine-off'],
  ['slate', 'factory message-circle bone search'],
];
const TINT_OF = Object.fromEntries(OF.flatMap(([tint, list]) => list.split(' ').map((n) => [n, tint]))) as Record<string, Tint>;

/** Чаттың боялған тақырып белгісі. Сервер жинақтан тыс ат берсе, жалпы белгі шығады. */
export function TopicIcon({ name, size }: { name?: string; size?: number }) {
  const n = has(name) ? name : 'message-circle';
  return <Tile glyph={TOPIC_GLYPH[n]} tint={TINT_OF[n] ?? 'slate'} size={size} />;
}

// Бұрынғы чаттардың атауы эмодзимен басталатын: ол иконкаға ауысады.
const OLD: [RegExp, TopicIconName][] = [
  [/🍖|🥩|🐄|🐂|🐑/u, 'beef'], [/🍗|🐔|🐓/u, 'drumstick'], [/🥓|🌭|🐖|🐷/u, 'ham'], [/🐟|🍣|🦐|🐠/u, 'fish'], [/🥚|🍳/u, 'egg'], [/🥛|🍼/u, 'milk'], [/🧀/u, 'cheese'],
  [/🍞|🥐|🥖/u, 'croissant'], [/🥪|🌯|🥙|🌮/u, 'sandwich'], [/🍕/u, 'pizza'], [/🍔|🍟/u, 'hamburger'], [/🍲|🍜|🥣/u, 'soup'], [/🥗/u, 'salad'], [/🍽|🍴/u, 'utensils'],
  [/☕|🍵/u, 'coffee'], [/🥤|🧃/u, 'cup-soda'], [/🍷|🍺|🍾|🍸/u, 'wine-off'], [/💧/u, 'droplet'], [/🍬|🍭/u, 'candy'], [/🍪|🍫/u, 'cookie'], [/🍰|🎂|🧁/u, 'cake-slice'], [/🍦|🍨/u, 'ice-cream-cone'],
  [/🍎|🍓|🍇|🍊/u, 'apple'], [/🥕|🥦/u, 'carrot'], [/🌾/u, 'wheat'], [/🥜/u, 'nut'], [/🧪|⚗/u, 'flask-conical'], [/🔬/u, 'microscope'], [/🦴/u, 'bone'], [/🌿|🌱|🍃/u, 'leaf'], [/💊/u, 'pill'], [/💉/u, 'syringe'],
  [/💄|💅|✨/u, 'sparkles'], [/🏪|🏬/u, 'store'], [/🛒|🛍/u, 'shopping-cart'], [/📦/u, 'package'], [/🏭/u, 'factory'], [/📍|🗺/u, 'map-pin'], [/🏢/u, 'building-2'], [/🏨/u, 'hotel'], [/✈/u, 'plane'],
  [/📜|📄|📋/u, 'scroll-text'], [/✅|☑/u, 'badge-check'], [/❌|🚫|⛔/u, 'circle-x'], [/⚠/u, 'triangle-alert'], [/📅|⏰|⏳/u, 'calendar-clock'], [/📖|📚|📿/u, 'book-open'], [/🌙|🕌/u, 'moon-star'], [/🤲|🤝/u, 'hand-heart'],
  [/⚖/u, 'scale'], [/📷|📸/u, 'camera'], [/📞|☎/u, 'phone'], [/🌍|🌐|🌎/u, 'globe'], [/🔍|🔎/u, 'search'],
];
const LEAD = /^(?:[\p{Extended_Pictographic}\p{Emoji_Modifier}\p{Regional_Indicator}\u200d\ufe0f\u20e3]|\s)+/u;

/** Атауды эмодзиден тазалап, оған сай иконканы табады. */
export function splitTitle(raw: string): { title: string; icon?: string } {
  const lead = LEAD.exec(raw)?.[0] ?? '';
  const title = raw.slice(lead.length).trim();
  if (!lead.trim() || !title) return { title: raw.trim() };
  return { title, icon: OLD.find(([re]) => re.test(lead))?.[1] };
}
