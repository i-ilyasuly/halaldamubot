import { fetch as streamFetch } from 'expo/fetch';

// Мобильді API клиенті (Cloud Function `mobile_api`). Базалық URL — ортадан.
// Әдепкі — сынақ функциясы (Antigravity деплойы); өндіріске шығарғанда EXPO_PUBLIC_API_BASE арқылы ауыстырылады.
const BASE = process.env.EXPO_PUBLIC_API_BASE ?? 'https://halal-mobile-api-test-aemuxkh4bq-uc.a.run.app';
export const API_BASE = BASE;
export const APP_SCHEMA = 1;

let onUpdateRequired: (() => void) | null = null;
export function setUpdateRequiredHandler(fn: (() => void) | null) {
  onUpdateRequired = fn;
}

export type ReleaseItem = { icon: string; tint: string; title: string; desc: string };
export type AppVersionPayload = {
  mode: 'force' | 'soft' | 'ok';
  platform: 'android' | 'ios';
  current_build: number;
  current_version: string;
  min_build: number;
  latest_build: number;
  latest_version: string;
  size_mb: number | null;
  update_url: string;
  title: string;
  subtitle: string;
  items: ReleaseItem[];
  checked_at: string;
};

async function get<T>(path: string, params: Record<string, string | number> = {}): Promise<T> {
  const qs = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();
  const res = await fetch(`${BASE}${path}${qs ? `?${qs}` : ''}`, { headers: { 'X-App-Schema': String(APP_SCHEMA) } });
  if (res.status === 426) {
    onUpdateRequired?.();
    throw new Error('update_required');
  }
  if (!res.ok) throw new Error(`api_${res.status}`);
  return res.json() as Promise<T>;
}

export type ApiItem =
  | { kind: 'company'; id: string; title: string; status: 'active' | 'expired' | 'revoked' | 'unknown'; date_end: string; region: string; address: string; lat: number | null; lon: number | null; image_url?: string }
  | { kind: 'additive'; id: string; title: string; name: string; info: string; status: 'halal' | 'haram' | 'doubtful' };

/** Зерттелген мекеменің тауары (сервердегі org_catalog.py). photos — соңына `_320.webp` не `_1080.webp` жалғанатын адрестер. */
export type ApiProduct = {
  id: string; name: string; weight: string; price: string; barcode: string; org: string; org_title: string;
  org_total?: number;
  /** listed — ҚМДБ тізімінде; restaurant — мейрамхана сертификаты; unlisted — өндірушісінде сертификат бар, тауар тізімі жарияланбаған; water — кәдімгі қоспасыз ауыз су (сертификат талап етілмейді). */
  status: 'listed' | 'restaurant' | 'unlisted' | 'expired' | 'none' | 'unclear' | 'nonfood' | 'water' | 'pork';
  until: string; note: string; photos: string[];
};
/** Брендтің тауарларының мәртебесі бірдей ме: ok мен unlisted-тен басқасында брендке қарап «халал» деуге болмайды. */
export type Verdict = 'ok' | 'unlisted' | 'mixed' | 'pork' | 'expired' | 'none' | 'unclear' | '';
export type BrandCheck = { org: string; title: string; verdict: Verdict; total: number; products: ApiProduct[] };

export type PlaceCategory = 'restaurant' | 'store' | 'manufacturer' | 'other';
export type ApiPlace = { image_url?: string; id: string; title: string; address: string; region: string; status: 'active' | 'expired' | 'revoked'; date_end: string; lat: number | null; lon: number | null; distance_m: number | null; // null — мекенжайы бар, бірақ картадағы нүктесі белгісіз
  category?: PlaceCategory;
  tags?: string; // тағам, қызмет түрі және «Не сатады» кілт сөздері
  approx?: boolean }; // нүкте дәл үйі емес, көрші үй: қашықтық «≈» белгісімен

export type OrgVariant = 'place' | 'manufacturer';
export type OrgAlertFilter = 'pork' | 'uncertified' | 'pending' | null;
export type ApiOrgProduct = ApiProduct & { category?: string };
export type ApiOrgAlert = {
  level: 'pork' | 'warn' | 'expired' | 'revoked';
  title: string;
  short_title: string;
  body: string;
  cta: string;
  filter: OrgAlertFilter;
};
export type ApiOrgCert = { number: string; until: string; status: 'active' | 'expired' | 'revoked' | 'soon' | 'none'; title: string; url: string; city?: string };
export type ApiOrgCity = {
  name: string;
  status: 'active' | 'soon' | 'expired' | 'revoked' | 'none';
  cert_number: string;
  cert_until: string;
  cert_url: string;
  branch_count: number;
  lat: number | null;
  lon: number | null;
};
export type ApiOrgField = { group: string; name: string; value: string };
export type ApiOrgFaq = { q: string; a: string };
export type ApiOrgBranch = { id: string; name: string; city: string; address: string; lat: number | null; lon: number | null; note?: string };
export type ApiOrgDetail = {
  found: boolean;
  org_key: string;
  id: string;
  title: string;
  variant: OrgVariant;
  category: PlaceCategory;
  kind_label: string;
  city: string;
  default_city?: string;
  cities?: ApiOrgCity[];
  address: string;
  lat: number | null;
  lon: number | null;
  status: 'active' | 'soon' | 'expired' | 'revoked' | 'none';
  cert_number: string;
  cert_until: string;
  cert_url: string;
  certificates: ApiOrgCert[];
  cover_photo: string;
  logo_url: string;
  counts: { total: number; certified: number; pending: number; uncertified: number; pork: number; nonfood: number; water?: number };
  alert: ApiOrgAlert | null;
  products: ApiOrgProduct[];
  categories: string[];
  visual_tags?: string[];
  desc: string[];
  fields: ApiOrgField[];
  conflicts: string[];
  faq: ApiOrgFaq[];
  branches: ApiOrgBranch[];
  suggestions: string[];
  verified_at: string;
};

export type ChatTipSlot = 'place' | 'product' | 'fatwa';
export type ChatTipTod = 'any' | 'morning' | 'lunch' | 'evening';
export type ChatTipSeason = 'any' | 'winter' | 'summer' | 'ramadan' | 'qurban';
export type ChatTipItem = { text: string; city?: string; tod?: ChatTipTod; season?: ChatTipSeason };
export type ChatTipsPayload = {
  version: string;
  source: 'gemini' | 'fallback';
  model: string;
  lang: 'kz' | 'ru';
  city: string;
  generated_at: string;
  slots: Record<ChatTipSlot, ChatTipItem[]>;
};

export const api = {
  appVersion: (platform: 'android' | 'ios', build: number, version: string, lang: 'kz' | 'ru') =>
    get<AppVersionPayload>('/v1/app/version', { platform, build, version, lang }),
  chatTips: (lang: 'kz' | 'ru', city = '') =>
    get<ChatTipsPayload>('/v1/chat/tips', { lang, ...(city ? { city } : {}) }),
  // brand — мекеме аталуы мүмкін сұрақ: танылса, тек соның орындары келеді (жауапта brand — танылған атау).
  // stopped — картаға сертификаты тоқтатылғандары да керек (статусы revoked).
  // kind: eat — тамақтану, shop — дүкен, visit — баруға болатынның бәрі; count — радиустағы толық саны.
  places: (lat: number, lon: number, radius_km: number, limit = 3, kind?: 'eat' | 'shop' | 'visit', brand?: string, stopped = false) => get<{ count: number; brand?: string; items: ApiPlace[]; unplaced?: ApiPlace[] }>('/v1/places', { lat, lon, radius_km, limit, ...(kind ? { kind } : {}), ...(brand ? { brand } : {}), ...(stopped ? { stopped: 1 } : {}) }),
  /** Мекеме бетінің толық паспорты: бір бренд = бір бет, қалалар бойынша сертификат пен филиалдар. */
  org: (id: string, lang: 'kz' | 'ru' = 'kz', city = '') => get<ApiOrgDetail>('/v1/org', { id, lang, ...(city ? { city } : {}) }),
  /** Векторлық индекс арқылы 0 теңгелік ұқсас белсенді халал өнімдерді табу. */
  similarProducts: (productId: string, city = '', limit = 6) =>
    get<{ product_id: string; city: string; items: ApiProduct[]; ms?: number }>('/v1/products/similar', {
      product_id: productId,
      ...(city ? { city } : {}),
      limit,
    }),
  search: (q: string) => get<{ query: string; count: number; items: ApiItem[]; rescued_category?: string }>('/v1/search', { q }),
  barcode: (code: string) => get<{
    barcode: string;
    match: 'none' | 'possible' | 'product';
    candidates: ApiItem[];
    products?: ApiProduct[];
    product?: { name: string; brands: string; ingredients_text: string } | null;
    disclaimer: string;
    ingredient_check?: {
      risk: 'clean' | 'doubtful' | 'haram' | 'insufficient_info';
      flags: string[];
      has_pork_or_alcohol?: boolean;
      has_gelatin?: boolean;
      has_carmine_or_insect?: boolean;
      has_suspicious_ecodes?: boolean;
    };
  }>(`/v1/barcode/${code}`),
  /** Зерттелген штрих-кодтардың ықшам офлайн пакеті (дүкен ішінде интернетсіз 0 мс тексеру үшін). */
  barcodes: () => get<{ count: number; barcodes: Record<string, ApiProduct> }>('/v1/barcodes'),
  /** ҚМДБ halaldamu.kz QR-кодын тірі базадан тексеру. */
  qr: (url: string) => get<{ qmdb: boolean; match: 'id' | 'cert' | 'slug' | 'none'; item: (ApiItem & { image_url?: string }) | null }>('/v1/qr', { url }),
  /** Тауарларының бәрі бірдей расталмаған брендтер + паспорттардағы қосымша атаулар (алиастар). */
  brands: () => get<{ careful: Record<string, Verdict>; aliases?: Record<string, string[]> }>('/v1/brands'),
  /** Сервердегі телефон көшірмесі ескірсе (20 сағ), жаңартқызады. Жауабын күтудің қажеті жоқ. */
  refresh: () => fetch(`${BASE}/v1/sync/refresh`, { method: 'POST' }),
  manifest: () => get<{ version: number; schema_version: number; updated_at?: string; counts?: { companies: number; ingredients: number; active?: number; outlets?: number; products?: number } }>('/v1/sync/manifest'),
  snapshot: (kind: 'companies' | 'ingredients') => get<{ version: number; items: { k: string; data: Record<string, unknown> }[] }>('/v1/sync/snapshot', { kind }),
  delta: (since: number) => get<Record<string, unknown>>('/v1/sync/delta', { since }),
};

// ---- Сканер: бір тауардың қиылған суреті (POST /v1/identify) ----
export type IdentifyScreen = {
  photo_side: string;
  readability: number;
  halal_mark: 'none' | 'qmdb' | 'other';
  has_haram_text: boolean;
  has_pork_or_alcohol?: boolean;
  has_doubtful_additive?: boolean;
  is_fake_logo: boolean;
};
export type Identified = {
  /** brand/maker/link/visual — базада расталған; guess — модельдің өз білімі ғана; none — базада жоқ. */
  match: 'brand' | 'maker' | 'link' | 'visual' | 'guess' | 'none';
  item: (ApiItem & { image_url?: string }) | null;
  /** 3072-dim визуалды индекс дәл таныған нақты өнім карточкасы. */
  product?: ApiProduct;
  /** Харам/мерзімі өткен/сертификатсыз өнімдегі белсенді халал баламалар. */
  alternatives?: ApiProduct[];
  /** Бренді зерттелген болса: дәл осы тауарларының мәртебесі. */
  studied?: BrandCheck;
  hint?: 'not_product' | 'blurry' | 'ingredients_back';
  screen?: IdentifyScreen;
  seen: { is_product: boolean; brand: string; product: string; halal_mark: 'none' | 'qmdb' | 'other'; confidence: number };
};
export async function identifyProduct(jpegB64: string, installId: string, city = ''): Promise<Identified> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 15_000);
  try {
    const res = await fetch(`${BASE}/v1/identify`, {
      method: 'POST', signal: stop.signal, body: JSON.stringify({ image_b64: jpegB64, image_mime: 'image/jpeg', ...(city ? { city } : {}) }),
      headers: { 'Content-Type': 'application/json', 'X-App-Schema': String(APP_SCHEMA), 'X-App-Install': installId },
    });
    if (!res.ok) throw new Error(`api_${res.status}`);
    return (await res.json()) as Identified;
  } finally { clearTimeout(timer); }
}

// ---- ЖИ агенті (POST /v1/chat) ----
export type AgentItem = (ApiItem extends infer T ? T : never) & { map_link?: string; image_url?: string; distance_m?: number; approx?: boolean; org_key?: string };
export type ApiComparisonCounts = {
  total: number;
  certified: number;
  pending: number;
  uncertified: number;
  pork: number;
  water?: number;
};
export type ApiComparisonSide = {
  id: string;
  org_key: string;
  title: string;
  kind_label?: string;
  region?: string;
  status: 'active' | 'soon' | 'expired' | 'revoked' | 'none';
  cert_until?: string;
  logo_url?: string;
  counts?: ApiComparisonCounts | null;
  pure_facility?: boolean | null;
};
export type ApiComparison = {
  left: ApiComparisonSide;
  right: ApiComparisonSide;
};
export type ApiXrayItem = {
  code: string;
  title: string;
  status: 'halal' | 'doubtful' | 'haram';
  summary: string;
};
export type AgentReply = {
  text: string;
  html?: string;
  items: AgentItem[];
  products?: ApiProduct[];
  alternatives?: ApiProduct[];
  suggestions?: string[];
  comparison?: ApiComparison | null;
  xray?: ApiXrayItem[];
  links: { title: string; url: string }[];
  needs_location: boolean;
  needs_city: boolean;
  saved_city?: string;
  available_cities?: string[];
  tools: string[];
  memory: string;
  transcript?: string;
};
export type AgentRequest = {
  want_title?: boolean;
  text: string;
  lang: 'kz' | 'ru';
  history: { role: 'user' | 'model'; text: string }[];
  lat?: number; lon?: number; city?: string;
  image_b64?: string; image_mime?: string;
  audio_b64?: string; audio_mime?: string;
  source?: 'voice';
};
export class AgentUnavailable extends Error {}
export class DailyLimit extends Error {}

export type StreamHandlers = {
  onDelta: (html: string) => void;
  onStatus?: (step: string, label?: string) => void;
  onTranscript?: (text: string) => void;
  onItems?: (items: AgentItem[]) => void;
  onProducts?: (products: ApiProduct[]) => void;
  onTitle?: (title: string, icon?: string) => void; // want_title берілсе, жауаптан кейін келеді
};

export type FeedbackPayload = {
  kind: 'up' | 'down' | 'report' | 'org_request';
  reason?: number;
  comment?: string;
  message_id?: string;
  question?: string;
  answer?: string;
  tools?: string[];
  lang?: 'kz' | 'ru';
};

const STREAM_OVERALL_MS = 45_000;
const STREAM_CHUNK_MS = 25_000;

// on берілсе, жауап боттағыдай бірте-бірте келеді (NDJSON ағыны); ескі сервер жай JSON қайтарады.
let warmedAt = 0;
/** Серверге алдын ала қосылады: байланыс орнап, сервер дайындалып тұрады, бірінші сұрақ күтпейді. 4 минутта бір реттен жиі емес. */
export function warmUp() {
  if (Date.now() - warmedAt < 240000) return;
  warmedAt = Date.now();
  // Чатпен бір байланыс қолданылуы үшін дәл сол streamFetch.
  streamFetch(`${BASE}/v1/warm`).then((r) => r.text()).catch(() => { warmedAt = 0; });
}

export async function sendFeedback(payload: FeedbackPayload, installId: string, accessToken?: string | null): Promise<boolean> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 10_000);
  try {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'X-App-Schema': String(APP_SCHEMA),
      'X-App-Install': installId,
    };
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
    const res = await fetch(`${BASE}/v1/feedback`, {
      method: 'POST',
      signal: stop.signal,
      headers,
      body: JSON.stringify(payload),
    });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

export async function askAgent(
  body: AgentRequest,
  installId: string,
  signal?: AbortSignal,
  on?: StreamHandlers,
  accessToken?: string | null,
): Promise<AgentReply> {
  const ctrl = new AbortController();
  let timedOut = false;
  const onOuterAbort = () => ctrl.abort();
  if (signal?.aborted) ctrl.abort();
  else signal?.addEventListener('abort', onOuterAbort, { once: true });
  const overallTimer = setTimeout(() => { timedOut = true; ctrl.abort(); }, STREAM_OVERALL_MS);
  const cleanupSignal = () => {
    clearTimeout(overallTimer);
    signal?.removeEventListener('abort', onOuterAbort);
  };

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-App-Schema': String(APP_SCHEMA),
    'X-App-Install': installId,
  };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  const send = () => streamFetch(`${BASE}/v1/chat`, {
    method: 'POST',
    signal: ctrl.signal,
    headers,
    body: JSON.stringify(on ? { ...body, stream: true } : body),
  });

  let res: Awaited<ReturnType<typeof streamFetch>>;
  try {
    res = await send();
    // Сервердің жаңа данасы қосылып жатқанда 500 келуі мүмкін: бір рет қайталаймыз, әйтпесе жай іздеуге түсіп кетеді.
    if (res.status >= 500 && !ctrl.signal.aborted) {
      await new Promise((done) => setTimeout(done, 1500));
      if (!ctrl.signal.aborted) res = await send();
    }
  } catch (e) {
    cleanupSignal();
    if (timedOut) throw new Error('timeout');
    throw e;
  }

  if (res.status === 429) { cleanupSignal(); throw new DailyLimit(); }
  // 404/405 — серверде бұл жол әлі жоқ; 5xx — агент уақытша қолжетімсіз. Екеуінде де қарапайым іздеуге өтеміз.
  if (res.status === 404 || res.status === 405 || res.status >= 500) { cleanupSignal(); throw new AgentUnavailable(); }
  if (!res.ok) { cleanupSignal(); throw new Error(`api_${res.status}`); }
  if (!res.headers.get('content-type')?.includes('ndjson') || !res.body) {
    try { return (await res.json()) as AgentReply; } finally { cleanupSignal(); }
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let final: AgentReply | null = null;
  let chunkTimer: ReturnType<typeof setTimeout> | null = null;
  const resetChunkTimer = () => {
    if (chunkTimer) clearTimeout(chunkTimer);
    chunkTimer = setTimeout(() => { timedOut = true; ctrl.abort(); reader.cancel().catch(() => {}); }, STREAM_CHUNK_MS);
  };
  // Бірінші қайтарылатыны — дайын жауап; атау (title) артынан фонда оқылады.
  const answer = new Promise<AgentReply>((resolve, reject) => {
    (async () => {
      try {
        for (;;) {
          resetChunkTimer();
          const { done, value } = await reader.read();
          if (chunkTimer) { clearTimeout(chunkTimer); chunkTimer = null; }
          buf += value ? decoder.decode(value, { stream: true }) : '';
          const lines = buf.split('\n');
          buf = done ? '' : lines.pop() ?? '';
          for (const line of lines) {
            if (!line.trim()) continue;
            let ev: { type: string; html?: string; step?: string; label?: string; title?: string; icon?: string; more?: boolean } & AgentReply;
            try {
              ev = JSON.parse(line);
            } catch {
              continue; // бүлінген жол ағынды құлатпайды
            }
            if (ev.type === 'delta' && ev.html) on?.onDelta(ev.html);
            else if (ev.type === 'status' && ev.step) on?.onStatus?.(ev.step, ev.label);
            else if (ev.type === 'transcript' && ev.text) on?.onTranscript?.(ev.text);
            else if (ev.type === 'items') on?.onItems?.(ev.items);
            else if (ev.type === 'products') on?.onProducts?.(ev.products ?? []);
            else if (ev.type === 'final') { final = ev; resolve(ev); if (!ev.more) return; }
            else if (ev.type === 'title') { if (ev.title) on?.onTitle?.(ev.title, ev.icon); return; }
            else if (ev.type === 'error') throw new AgentUnavailable();
          }
          if (done) { if (!final) throw new AgentUnavailable(); return; }
        }
      } catch (e) {
        if (!final) reject(timedOut ? new Error('timeout') : e);
      } finally {
        if (chunkTimer) { clearTimeout(chunkTimer); chunkTimer = null; }
        cleanupSignal();
        reader.cancel().catch(() => {});
        try { reader.releaseLock(); } catch { /* locked/released */ }
      }
    })();
  });
  return answer;
}
