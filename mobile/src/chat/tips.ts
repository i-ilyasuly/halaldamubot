import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, ChatTipItem, ChatTipSeason, ChatTipSlot, ChatTipsPayload, ChatTipTod } from '../api/client';
import { getLang } from '../i18n';
import { ALL_KZ, prefsStore } from '../prefs';

const CACHE_KEY = 'chat.tips.v1';
const SEEN_KEY = 'chat.tips.seen.v1';
const REFRESH_MS = 12 * 60 * 60 * 1000;
const FALLBACK_REFRESH_MS = 10 * 60 * 1000; // сервер fallback қайтарса, 12 сағат емес 10 мин кейін қайта тексереді
const SEEN_MAX = 18;
const MAX_TIP_LEN = 34;

export type TipLang = 'kz' | 'ru';
export type CachedTips = {
  key: string; // `${lang}|${city}`
  fetchedAt: number;
  version: string;
  source?: string;
  slots: Record<ChatTipSlot, ChatTipItem[]>;
};

// Офлайн не сервер қолжетімсіз кездегі тексерілген статикалық резерв (3 слот: place, product, fatwa).
const STATIC_SLOTS: Record<TipLang, Record<ChatTipSlot, ChatTipItem[]>> = {
  kz: {
    place: [
      { text: 'Жақын маңдағы халал кафелер', city: '', tod: 'lunch', season: 'any' },
      { text: 'Халал бургер қайда бар?', city: '', tod: 'evening', season: 'any' },
      { text: 'Халал дүкен іздеп бер', city: '', tod: 'any', season: 'any' },
      { text: 'Маңайда халал донер бар ма?', city: '', tod: 'lunch', season: 'any' },
      { text: 'Халал ет қайдан аламын?', city: '', tod: 'morning', season: 'any' },
      { text: 'Bahandi сертификаты бар ма?', city: '', tod: 'evening', season: 'any' },
      { text: 'Таңғы асқа халал орын бар ма?', city: '', tod: 'morning', season: 'any' },
      { text: 'Халал пицца қайда бар?', city: '', tod: 'evening', season: 'any' },
      { text: 'Халал шайхана іздеп бер', city: '', tod: 'lunch', season: 'any' },
    ],
    product: [
      { text: 'E471 халал ма?', city: '', tod: 'any', season: 'any' },
      { text: 'E120 неден жасалады?', city: '', tod: 'any', season: 'any' },
      { text: 'E322 рұқсат па?', city: '', tod: 'any', season: 'any' },
      { text: 'E476 халал ма?', city: '', tod: 'any', season: 'any' },
      { text: 'Желатин халал ма?', city: '', tod: 'any', season: 'any' },
      { text: 'E904 деген не?', city: '', tod: 'any', season: 'any' },
      { text: 'Глицерин халал ма?', city: '', tod: 'any', season: 'any' },
      { text: 'Кармин (E120) үкімі қандай?', city: '', tod: 'any', season: 'any' },
    ],
    fatwa: [
      { text: 'Шұжықтың құрамын тексеру', city: '', tod: 'any', season: 'any' },
      { text: 'Сертификатты қалай тексеремін?', city: '', tod: 'any', season: 'any' },
      { text: 'Сырда қандай фермент болады?', city: '', tod: 'morning', season: 'any' },
      { text: 'Тіс пастасы халал ма?', city: '', tod: 'morning', season: 'any' },
      { text: 'Дәрі капсуласы неден жасалады?', city: '', tod: 'any', season: 'winter' },
      { text: 'Мармеладта желатин бар ма?', city: '', tod: 'any', season: 'any' },
      { text: 'Коллаген ішуге бола ма?', city: '', tod: 'any', season: 'any' },
      { text: 'Теңіз өнімдері халал ма?', city: '', tod: 'any', season: 'any' },
    ],
  },
  ru: {
    place: [
      { text: 'Халяль-кафе рядом', city: '', tod: 'lunch', season: 'any' },
      { text: 'Где есть халяль-бургер?', city: '', tod: 'evening', season: 'any' },
      { text: 'Найди халяль-магазин', city: '', tod: 'any', season: 'any' },
      { text: 'Есть халяль-донер рядом?', city: '', tod: 'lunch', season: 'any' },
      { text: 'Где купить халяль-мясо?', city: '', tod: 'morning', season: 'any' },
      { text: 'У Bahandi есть сертификат?', city: '', tod: 'evening', season: 'any' },
      { text: 'Где позавтракать халяль?', city: '', tod: 'morning', season: 'any' },
      { text: 'Где есть халяль-пицца?', city: '', tod: 'evening', season: 'any' },
      { text: 'Найди халяль-чайхану', city: '', tod: 'lunch', season: 'any' },
    ],
    product: [
      { text: 'E471 — это халяль?', city: '', tod: 'any', season: 'any' },
      { text: 'Из чего делают E120?', city: '', tod: 'any', season: 'any' },
      { text: 'E322 разрешён?', city: '', tod: 'any', season: 'any' },
      { text: 'E476 — это халяль?', city: '', tod: 'any', season: 'any' },
      { text: 'Желатин — это халяль?', city: '', tod: 'any', season: 'any' },
      { text: 'Что такое E904?', city: '', tod: 'any', season: 'any' },
      { text: 'Глицерин — это халяль?', city: '', tod: 'any', season: 'any' },
      { text: 'Кармин (E120) — халяль?', city: '', tod: 'any', season: 'any' },
    ],
    fatwa: [
      { text: 'Проверить состав колбасы', city: '', tod: 'any', season: 'any' },
      { text: 'Как проверить сертификат?', city: '', tod: 'any', season: 'any' },
      { text: 'Какой фермент в сыре?', city: '', tod: 'morning', season: 'any' },
      { text: 'Зубная паста — халяль?', city: '', tod: 'morning', season: 'any' },
      { text: 'Из чего капсулы лекарств?', city: '', tod: 'any', season: 'winter' },
      { text: 'Есть ли желатин в мармеладе?', city: '', tod: 'any', season: 'any' },
      { text: 'Можно ли пить коллаген?', city: '', tod: 'any', season: 'any' },
      { text: 'Морепродукты — это халяль?', city: '', tod: 'any', season: 'any' },
    ],
  },
};

const SLOT_ORDER: ChatTipSlot[] = ['place', 'product', 'fatwa'];

function todayIso(date = new Date()): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function currentTod(date = new Date()): ChatTipTod {
  const h = date.getHours();
  if (h >= 6 && h < 12) return 'morning';
  if (h >= 12 && h < 17) return 'lunch';
  if (h >= 17 && h < 24) return 'evening';
  return 'any';
}

export function currentSeason(date = new Date()): ChatTipSeason {
  const m = date.getMonth() + 1;
  if (m === 12 || m === 1 || m === 2) return 'winter';
  if (m >= 6 && m <= 8) return 'summer';
  return 'any';
}

function cleanSlotItems(raw: unknown): ChatTipItem[] {
  if (!Array.isArray(raw)) return [];
  const out: ChatTipItem[] = [];
  const seen = new Set<string>();
  for (const x of raw) {
    if (!x || typeof x !== 'object') continue;
    const text = String((x as ChatTipItem).text ?? '').trim();
    if (text.length < 6 || text.length > MAX_TIP_LEN) continue;
    const key = text.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({
      text,
      city: typeof (x as ChatTipItem).city === 'string' ? (x as ChatTipItem).city : '',
      tod: (x as ChatTipItem).tod ?? 'any',
      season: (x as ChatTipItem).season ?? 'any',
    });
  }
  return out;
}

function activeCity(): string {
  const p = prefsStore.get();
  if (p.area && p.area !== ALL_KZ) return p.area;
  return p.city || '';
}

function activeLang(): TipLang {
  return getLang() === 'ru' ? 'ru' : 'kz';
}

/** Таза іріктеуші функция (юнит-тест үшін бөлек шығарылды): 3 слоттан қала/уақыт/маусымға сай 1-ден таңдайды. */
export function selectTips(
  slots: Record<ChatTipSlot, ChatTipItem[]>,
  fallback: Record<ChatTipSlot, ChatTipItem[]>,
  opts: {
    city?: string;
    tod?: ChatTipTod;
    season?: ChatTipSeason;
    recent?: string[];
    prev?: string[];
    rand?: () => number;
  } = {},
): string[] {
  const city = (opts.city ?? '').trim();
  const tod = opts.tod ?? currentTod();
  const season = opts.season ?? currentSeason();
  const recentSet = new Set((opts.recent ?? []).map((s) => s.toLowerCase()));
  const prevSet = new Set((opts.prev ?? []).map((s) => s.toLowerCase()));
  const rand = opts.rand ?? Math.random;

  const chosen: string[] = [];
  const chosenSet = new Set<string>();

  for (const slot of SLOT_ORDER) {
    const rawPool = slots[slot]?.length ? slots[slot] : fallback[slot];
    // Басқа қаланың нақты мекемесін сүзіп тастаймыз
    let pool = rawPool.filter((item) => {
      if (slot !== 'place') return true;
      const ic = (item.city ?? '').trim();
      return !ic || (city !== '' && ic === city);
    });
    if (!pool.length) pool = fallback[slot];

    // Алдыңғы көрсетілген 3-тіктен және соңғы 18 көрсетілгеннен қашамыз (пул таусылмаса)
    const fresh = pool.filter((i) => !chosenSet.has(i.text.toLowerCase()) && !recentSet.has(i.text.toLowerCase()) && !prevSet.has(i.text.toLowerCase()));
    const notPrev = pool.filter((i) => !chosenSet.has(i.text.toLowerCase()) && !prevSet.has(i.text.toLowerCase()));
    const candidates = fresh.length ? fresh : (notPrev.length ? notPrev : pool);

    // Қала, уақыт және маусым бойынша салмақ қою: қыс/кеш бір-ақ сұрауға байланып қалмас үшін +1 жұмсақ артықшылық.
    const scored = candidates.map((item) => {
      let score = 1;
      if (slot === 'place' && city && item.city === city) score += 2;
      if (item.tod && item.tod !== 'any' && item.tod === tod) score += 1;
      if (item.season && item.season !== 'any' && item.season === season) score += 1;
      return { item, score };
    });
    const maxScore = Math.max(...scored.map((s) => s.score));
    // Ең жоғары топтан (не соған жақын топтан) кездейсоқ таңдаймыз
    const top = scored.filter((s) => s.score >= Math.max(1, maxScore - 1));
    const pick = top[Math.floor(rand() * top.length)]?.item ?? candidates[0];
    if (pick) {
      chosen.push(pick.text);
      chosenSet.add(pick.text.toLowerCase());
    }
  }
  return chosen;
}

let cached: CachedTips | null = null;
let recentSeen: string[] = [];
let lastShown: string[] = [];
let lastPickedTag = 'static';
let initPromise: Promise<void> | null = null;
let inflight: Promise<void> | null = null;
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((fn) => {
    try { fn(); } catch { /* ignore */ }
  });
}

async function loadCache(): Promise<void> {
  initPromise ??= (async () => {
    try {
      const [rawPack, rawSeen] = await Promise.all([
        AsyncStorage.getItem(CACHE_KEY),
        AsyncStorage.getItem(SEEN_KEY),
      ]);
      if (rawPack) {
        const parsed = JSON.parse(rawPack) as Partial<CachedTips>;
        if (parsed && typeof parsed.key === 'string' && parsed.slots) {
          cached = {
            key: parsed.key,
            fetchedAt: typeof parsed.fetchedAt === 'number' ? parsed.fetchedAt : 0,
            version: typeof parsed.version === 'string' ? parsed.version : '',
            source: typeof parsed.source === 'string' ? parsed.source : undefined,
            slots: {
              place: cleanSlotItems(parsed.slots.place),
              product: cleanSlotItems(parsed.slots.product),
              fatwa: cleanSlotItems(parsed.slots.fatwa),
            },
          };
        }
      }
      if (rawSeen) {
        const arr = JSON.parse(rawSeen);
        if (Array.isArray(arr)) {
          recentSeen = arr.filter((s): s is string => typeof s === 'string').slice(-SEEN_MAX);
        }
      }
    } catch {
      // Бүлінген кэш қосымшаны бұзбауы тиіс.
    }
  })();
  return initPromise;
}

async function refresh(force = false): Promise<void> {
  await loadCache();
  await prefsStore.ready().catch(() => {});
  const lang = activeLang();
  const city = activeCity();
  const key = `${lang}|${city}`;
  const now = Date.now();
  const today = todayIso();
  const ttl = cached?.source === 'fallback' ? FALLBACK_REFRESH_MS : REFRESH_MS;
  const sameDay = !cached?.version || cached.version === today;
  if (!force && cached && cached.key === key && sameDay && now - cached.fetchedAt < ttl) {
    return;
  }
  if (inflight) return inflight;
  inflight = (async () => {
    try {
      const payload: ChatTipsPayload = await api.chatTips(lang, city);
      if (!payload || !payload.slots) return;
      const next: CachedTips = {
        key,
        fetchedAt: Date.now(),
        version: payload.version || today,
        source: payload.source || undefined,
        slots: {
          place: cleanSlotItems(payload.slots.place),
          product: cleanSlotItems(payload.slots.product),
          fatwa: cleanSlotItems(payload.slots.fatwa),
        },
      };
      if (next.slots.place.length || next.slots.product.length || next.slots.fatwa.length) {
        const nextTag = `${next.version}|${next.source ?? 'net'}|${next.key}`;
        const upgraded = lastPickedTag === 'static' || nextTag !== lastPickedTag;
        cached = next;
        await AsyncStorage.setItem(CACHE_KEY, JSON.stringify(next)).catch(() => {});
        if (upgraded && (next.source === 'gemini' || lastPickedTag === 'static')) {
          emit();
        }
      }
    } catch {
      // Офлайн кезде үнсіз өткіземіз: телефондағы кэш не статикалық резерв жұмыс істей береді.
    } finally {
      inflight = null;
    }
  })();
  return inflight;
}

/** 0 мс синхронды таңдау: кэштелген ЖИ пакетінен (жоқ болса резервтен) 3 тың сұрау қайтарады. */
export function nextTips(): string[] {
  const lang = activeLang();
  const city = activeCity();
  const key = `${lang}|${city}`;
  const fallback = STATIC_SLOTS[lang];
  // Егер кэште дәл осы тілдің пакеті бар болса қолданамыз (қала өзгерсе де жалпы/product/fatwa жарайды)
  const hasCached = !!(cached && cached.key.startsWith(`${lang}|`));
  const useCached = hasCached ? cached!.slots : fallback;
  lastPickedTag = hasCached ? `${cached!.version}|${cached!.source ?? 'net'}|${cached!.key}` : 'static';
  const picked = selectTips(useCached, fallback, {
    city,
    tod: currentTod(),
    season: currentSeason(),
    recent: recentSeen,
    prev: lastShown,
  });
  lastShown = picked;
  recentSeen = [...recentSeen.filter((s) => !picked.includes(s)), ...picked].slice(-SEEN_MAX);
  AsyncStorage.setItem(SEEN_KEY, JSON.stringify(recentSeen)).catch(() => {});
  // Егер кэш жоқ не тіл/қала/күн ауысып кетсе, фонда үнсіз жаңартып қоямыз
  if (!cached || cached.key !== key || cached.version !== todayIso()) {
    void refresh();
  }
  return picked;
}

function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}

export const tipsStore = {
  ready: loadCache,
  refresh,
  nextTips,
  subscribe,
};
