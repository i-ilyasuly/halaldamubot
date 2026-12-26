import React from 'react';
import Svg, { Path } from 'react-native-svg';
import { TOPIC_PATHS, TopicIconName } from './topicPaths';

const has = (n: string | undefined): n is TopicIconName => !!n && Object.prototype.hasOwnProperty.call(TOPIC_PATHS, n);

/** Чаттың тақырып иконкасы. Сервер жинақтан тыс ат берсе, жалпы белгі шығады. */
export function TopicIcon({ name, color, size = 20 }: { name?: string; color: string; size?: number }) {
  const paths = TOPIC_PATHS[has(name) ? name : 'message-circle'];
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      {paths.map((d) => <Path key={d} d={d} stroke={color} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" />)}
    </Svg>
  );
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
