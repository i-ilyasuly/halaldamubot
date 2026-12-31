import type { ApiOrgDetail, ApiOrgProduct, OrgAlertFilter, OrgVariant } from '../../api/client';
import type { GlyphName, StatusKind } from '../../theme/glyphs';
import { t } from '../../i18n';
import { shortAddress } from '../address';
import type { PlaceDetail } from '../store';

export type OrgTab = 'products' | 'passport' | 'branches';
export type ProductBucket = 'all' | 'certified' | 'pending' | 'uncertified' | 'pork';

const BRAND_CITIES_RE =
  /^(?:Алматы|Астана|Шымкент|Қарағанды|Караганда|Ақтөбе|Актобе|Атырау|Ақтау|Актау|Тараз|Түркістан|Туркестан|Павлодар|Семей|Өскемен|Орал|Уральск|Қостанай|Костанай|Қызылорда|Кызылорда|Петропавл|Петропавловск|Көкшетау|Кокшетау|Талдықорған|Талдыкорган|Жезқазған|Жезказган|Есік|Қаскелең|Қордай|Сарыағаш|Екібастұз|Теміртау|Рудный|Беларусь|Ресей|Россия|Өзбекстан|Узбекистан|Түркия|Турция|Қырғызстан|Кыргызстан|БАӘ|ОАЭ|Қытай|Китай|Германия|Польша|Украина)(?:\s+облысы|\s+обл\.?)?$/i;

/** Брендтің ресми негізгі атауы: тауар тізімдері мен қала/заңды жақшаларын алып тастайды («Zigi-Zagi, Zigi-Чай, Zigi Cola» → «Zigi-Zagi»). */
export function cleanBrandTitle(title: string): string {
  let s = String(title || '').replace(/\s+/g, ' ').trim();
  if (!s) return '';
  const mLegal = /^(?:ИП|ТОО|АО|ЖК|ЖШС|КХ|ФХ|ШҚ|ПК|ТМ|СПК)\s+[«"“]([^«»"“”]+)[»"”]\s*(?:\(([^()]{2,40})\))?$/i.exec(s);
  if (mLegal) return (mLegal[2] || mLegal[1]).trim();

  const mMulti = /^([^()]+)\(([^()]{2,50})\)$/.exec(s);
  if (mMulti) {
    const partsBefore = mMulti[1].split(/[,;]/).map((x) => x.trim()).filter(Boolean);
    const insideFirst = mMulti[2].split(/[,;]/)[0].trim();
    const insideClean = insideFirst.replace(/\s+(?:ЖШС|ТОО|АО|ИП|ЖК|ПК|ООО|LTD|LLC)$/i, '').trim();
    if (partsBefore.length >= 3 && insideClean && !BRAND_CITIES_RE.test(insideClean) && !/(?:\bоблысы\b|\bобл\b)/i.test(insideClean)) {
      return insideClean;
    }
  }

  const mG = /^«\s*([^«»]+?)\s*»(.*)$/.exec(s) || /^[“"]\s*([^“”"]+?)\s*[”"](.*)$/.exec(s);
  if (mG) {
    const inner = mG[1].trim();
    const rest = mG[2].trim();
    if (inner.length === 2 && rest && !/^[,;«"“]|^(?:ЖК|ЖШС|ШҚ|ИП|ТОО|АО|ПК)\b/i.test(rest)) {
      const w = rest.split(/\s+/)[0];
      if (w && !BRAND_CITIES_RE.test(w)) return `${inner} ${w}`;
    }
    if (inner) return inner;
  }

  const noParen = s.replace(/\s*\([^()]*\)/g, '').trim();
  if (noParen.length >= 2) s = noParen;
  s = s.split(/[,;]/)[0].trim();
  if (s.length >= 2 && ((s.startsWith('«') && s.endsWith('»')) || (/^["“‘]/.test(s) && /["”’]$/.test(s)))) {
    s = s.slice(1, -1).trim();
  } else if (s.startsWith('«') && !s.includes('»')) {
    s = s.replace(/^«+/, '').replace(/[»"”’'\s]+$/, '');
  } else if (s.endsWith('»') && !s.includes('«')) {
    s = s.replace(/»+$/, '').trim();
  }
  return s.trim();
}

/** Сервер жауабы келгенше (0 мс) карта карточкасының дерегінен алғашқы бет күйін құрады. */
export function seedToDetail(p: PlaceDetail): ApiOrgDetail {
  const category = p.category ?? 'other';
  const variant: OrgVariant = category === 'manufacturer' ? 'manufacturer' : 'place';
  const status: ApiOrgDetail['status'] =
    p.tone === 'haram' ? 'revoked' : p.tone === 'expired' ? 'expired' : p.tone === 'warn' ? 'soon' : 'active';
  const untilMatch = (p.until ?? p.cert ?? '').match(/\d{2}\.\d{2}\.\d{4}/);
  const certUntil = untilMatch ? untilMatch[0] : '';
  const numMatch = (p.cert ?? '').match(/№\s*([A-Za-z0-9/-]+)/);
  const certNum = numMatch ? numMatch[1] : '';
  const cleanAddr = p.address || p.subtitle || '';
  const cityPart = cleanAddr.split(',')[0]?.trim() || '';
  const kindDefault =
    category === 'manufacturer'
      ? t('cat.manufacturer')
      : category === 'restaurant'
        ? t('cat.restaurant')
        : category === 'store'
          ? t('cat.store')
          : '';

  return {
    found: true,
    org_key: '',
    id: p.id,
    title: cleanBrandTitle(p.title) || p.title,
    variant,
    category,
    kind_label: kindDefault,
    city: cityPart,
    address: cleanAddr,
    lat: p.lat ?? null,
    lon: p.lon ?? null,
    status,
    cert_number: certNum,
    cert_until: certUntil,
    cert_url: '',
    certificates: certUntil || certNum ? [{ number: certNum, until: certUntil, status, title: cleanBrandTitle(p.title) || p.title, url: '' }] : [],
    cover_photo: p.image || '',
    logo_url: p.image || '',
    counts: { total: 0, certified: 0, pending: 0, uncertified: 0, pork: 0, nonfood: 0 },
    alert: null,
    products: [],
    categories: [],
    desc: [],
    fields: [],
    conflicts: [],
    faq: [],
    branches: cleanAddr
      ? [{ id: p.id, name: '', city: cityPart, address: cleanAddr, lat: p.lat ?? null, lon: p.lon ?? null }]
      : [],
    suggestions: [t('org.certMini', { num: '' }).includes('ҚМДБ') ? 'Куәлік қашанға дейін?' : 'До какого числа сертификат?'],
    verified_at: '',
  };
}

/** Жүктелген ApiOrgDetail ішінен нақты басылған филиалдың мекенжайы мен нүктесін сақтап біріктіреді. */
export function mergeSeedAndDetail(seed: PlaceDetail | null, remote: ApiOrgDetail): ApiOrgDetail {
  const cleanTitle = cleanBrandTitle(remote.title) || remote.title;
  const logo = remote.logo_url || seed?.image || '';
  if (!seed) return { ...remote, title: cleanTitle, logo_url: logo, cover_photo: logo };
  return {
    ...remote,
    title: cleanTitle,
    address: seed.address || remote.address,
    lat: typeof seed.lat === 'number' ? seed.lat : remote.lat,
    lon: typeof seed.lon === 'number' ? seed.lon : remote.lon,
    logo_url: logo,
    cover_photo: logo,
  };
}

/** Мәртебені бірыңғай StatusKind түсіне айналдырады. */
export function orgStatusKind(status: ApiOrgDetail['status']): StatusKind {
  if (status === 'revoked') return 'stopped';
  if (status === 'expired') return 'expired';
  if (status === 'soon') return 'soon';
  if (status === 'active') return 'active';
  return 'none';
}

/** Санатқа сай тақырып белгішесі: тамақтану → клош (reserve), өндіріс → зауыт/ғимарат (building-4), дүкен → shop. */
export function orgCategoryGlyph(d: ApiOrgDetail): GlyphName {
  if (d.variant === 'manufacturer') return 'building-4';
  if (d.category === 'store') return 'shop';
  if (d.category === 'restaurant') return 'reserve';
  return 'reserve';
}

/** Тақырып астындағы жол: орындарда «Бургерхана · Алматы, Абай даңғ., 44», өндірушілерде «Шұжық өндірушісі · Ақтөбе». */
export function orgSubtitle(d: ApiOrgDetail): string {
  const kind = d.kind_label.trim();
  if (d.variant === 'manufacturer') {
    const city = d.city.trim() || (d.address ? d.address.split(',')[0].trim() : '');
    return [kind, city].filter(Boolean).join(' · ');
  }
  const addr = d.address ? shortAddress(d.address) : d.city;
  const fullAddr = d.city && addr && !addr.toLowerCase().includes(d.city.toLowerCase()) ? `${d.city}, ${addr}` : addr || d.city;
  return [kind, fullAddr].filter(Boolean).join(' · ');
}

/** Куәлік жолағының мәтіні: «ҚМДБ куәлігі № 000255 · 24.08.2027 дейін». */
export function orgCertLine(d: ApiOrgDetail): string {
  if (d.status === 'revoked') return t('org.certBarRevoked');
  if (d.status === 'expired' && d.cert_until) {
    return d.cert_number
      ? `${t('org.certBarOnlyNum', { num: d.cert_number })} · ${t('card.expiredSub', { d: d.cert_until }).replace(/\.$/, '')}`
      : t('org.certBarExpired', { d: d.cert_until });
  }
  if (d.cert_number && d.cert_until) return t('org.certBar', { num: d.cert_number, d: d.cert_until });
  if (d.cert_until) return t('org.certBarNoNum', { d: d.cert_until });
  if (d.cert_number) return t('org.certBarOnlyNum', { num: d.cert_number });
  return '';
}

/** Екі нұсқадағы жасыл белгі сөзі: тамақтану/орын → «Халал», өндіруші → «Сертификатты». */
export function positiveBadgeLabel(variant: OrgVariant): string {
  return t(variant === 'manufacturer' ? 'org.kpiCertified' : 'org.kpiHalal');
}

/** Тауар карточкасының қысқа мәртебесі (түрі мен сөзі). */
export function productCardBadge(p: ApiOrgProduct, variant: OrgVariant): { kind: StatusKind; label: string; isPork: boolean } {
  if (p.status === 'listed' || p.status === 'restaurant') {
    return { kind: 'active', label: positiveBadgeLabel(variant), isPork: false };
  }
  if (p.status === 'pork') {
    return { kind: 'haram', label: t('org.kpiPork'), isPork: true };
  }
  if (p.status === 'unlisted' || p.status === 'unclear') {
    return { kind: 'expired', label: t('org.kpiPending'), isPork: false };
  }
  if (p.status === 'expired') {
    return { kind: 'expired', label: t('scan.expired'), isPork: false };
  }
  if (p.status === 'water') {
    return { kind: 'allowed', label: t('prod.waterShort'), isPork: false };
  }
  if (p.status === 'nonfood') {
    return { kind: 'none', label: t('prod.nonfood'), isPork: false };
  }
  return { kind: 'none', label: t('org.kpiUncertified'), isPork: false };
}

export function alertFilterToBucket(f: OrgAlertFilter): ProductBucket {
  if (f === 'pork') return 'pork';
  if (f === 'uncertified') return 'uncertified';
  if (f === 'pending') return 'pending';
  return 'all';
}

export function filterOrgProducts(
  products: ApiOrgProduct[],
  query: string,
  category: string,
  bucket: ProductBucket,
): ApiOrgProduct[] {
  const q = query.trim().toLowerCase();
  return products.filter((p) => {
    if (bucket === 'certified' && p.status !== 'listed' && p.status !== 'restaurant') return false;
    if (bucket === 'pending' && p.status !== 'unlisted' && p.status !== 'unclear') return false;
    if (bucket === 'uncertified' && p.status !== 'none' && p.status !== 'expired') return false;
    if (bucket === 'pork' && p.status !== 'pork') return false;
    if (category && category !== 'all' && (p.category || '').toLowerCase() !== category.toLowerCase()) return false;
    if (q) {
      const hay = `${p.name} ${p.category ?? ''} ${p.weight} ${p.barcode}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

// Веб-тексеріс (?demo=bahandi | ?demo=rokos) үшін Figma-мен бірдей екі нұсқа үлгісі.
const GCS_BAHANDI = 'https://storage.googleapis.com/momyn-t1-org-photos/bahandi';
export function demoOrgDetail(name: 'bahandi' | 'rokos'): ApiOrgDetail {
  if (name === 'rokos') {
    return {
      found: true,
      org_key: 'rokos',
      id: '470',
      title: 'Рокос',
      variant: 'manufacturer',
      category: 'manufacturer',
      kind_label: 'Шұжық өндірушісі',
      city: 'Ақтөбе',
      address: 'Ақтөбе, Өнеркәсіп аймағы, 14',
      lat: 50.2839,
      lon: 57.167,
      status: 'active',
      cert_number: '000128',
      cert_until: '04.02.2027',
      cert_url: 'https://halaldamu.kz/',
      certificates: [{ number: '000128', until: '04.02.2027', status: 'active', title: '«Рокос» ЖШС', url: 'https://halaldamu.kz/' }],
      cover_photo: '',
      logo_url: '',
      counts: { total: 18, certified: 11, pending: 5, uncertified: 0, pork: 2, nonfood: 0 },
      alert: {
        level: 'pork',
        title: 'Шошқа еті бар 2 өнім табылды',
        short_title: 'Шошқа еті бар 2 өнім табылды',
        body: '«Рокос» маркасымен шошқа етінен жасалған деликатес пен сосиска да сатылады. Сатып алғанда қаптамадағы өндірушіні тексеріңіз.',
        cta: 'Сол өнімдерді көру →',
        filter: 'pork',
      },
      products: [
        { id: 'r1', name: 'Колбаса вареная говяжья', category: 'Шұжық', weight: '1 кг', price: '', barcode: '', org: 'rokos', org_title: 'Рокос', status: 'listed', until: '04.02.2027', note: '', photos: [] },
        { id: 'r2', name: 'Сервелат Туркестан п/к', category: 'Шұжық', weight: '650 г', price: '', barcode: '', org: 'rokos', org_title: 'Рокос', status: 'listed', until: '04.02.2027', note: '', photos: [] },
        { id: 'r3', name: 'Сосиски Телячьи (свинина)', category: 'Сосиска', weight: '500 г', price: '', barcode: '', org: 'rokos', org_title: 'Рокос', status: 'pork', until: '', note: 'Құрамында шошқа еті көрсетілген.', photos: [] },
        { id: 'r4', name: 'Деликатес Гурман (свинина)', category: 'Деликатес', weight: '400 г', price: '', barcode: '', org: 'rokos', org_title: 'Рокос', status: 'pork', until: '', note: 'Құрамында шошқа еті көрсетілген.', photos: [] },
      ],
      categories: ['Сосиска', 'Шұжық', 'Деликатес'],
      desc: ['«Рокос» — Ақтөбе қаласындағы ет өнімдерін өндіруші кәсіпорын. ҚМДБ куәлігі № 000128, 04.02.2027 дейін жарамды.'],
      fields: [
        { group: 'Негізгі мәлімет', name: 'Заңды атауы', value: '«Рокос» ЖШС' },
        { group: 'Негізгі мәлімет', name: 'Түрі', value: 'Шұжық өндірушісі' },
      ],
      conflicts: ['«Рокос» маркасымен шошқа етінен жасалған 2 өнім сатылымда кездеседі.'],
      faq: [{ q: 'Шошқа еті қайсысында?', a: 'Сатылымдағы Гурман және жекелеген сосиска атауларында шошқа еті көрсетілген.' }],
      branches: [{ id: '470', name: 'Негізгі өндіріс', city: 'Ақтөбе', address: 'Ақтөбе, Өнеркәсіп аймағы, 14', lat: 50.2839, lon: 57.167 }],
      suggestions: ['Шошқа еті қайсысында?', 'Куәлік қашанға дейін?'],
      verified_at: '2026-12-30',
    };
  }
  return {
    found: true,
    org_key: 'bahandi',
    id: '18907#0',
    title: 'Bahandi',
    variant: 'place',
    category: 'restaurant',
    kind_label: 'Бургерхана',
    city: 'Алматы',
    address: 'Алматы, Абай даңғ., 44',
    lat: 43.2389,
    lon: 76.9154,
    status: 'active',
    cert_number: '000255',
    cert_until: '24.08.2027',
    cert_url: 'https://halaldamu.kz/kz/company/bahandi-2/',
    certificates: [{ number: '000255', until: '24.08.2027', status: 'active', title: 'Bahandi («ABDURAZZAK» ЖШС)', url: 'https://halaldamu.kz/kz/company/bahandi-2/' }],
    cover_photo: `${GCS_BAHANDI}/f57562a6719dc5b9_1080.webp`,
    logo_url: '',
    counts: { total: 36, certified: 18, pending: 2, uncertified: 16, pork: 0, nonfood: 0 },
    alert: {
      level: 'warn',
      title: 'Назар аударыңыз: 16 өнім сертификатсыз',
      short_title: '16 өнім сертификатсыз · Heinz тұздықтары',
      body: 'Бөлек сатылатын 3 тұздық — Heinz өнімі, ҚМДБ базасында жоқ. Сусындардың басым бөлігі де сертификатталмаған.',
      cta: 'Қай өнімдер? →',
      filter: 'uncertified',
    },
    products: [
      { id: 'b1', name: 'Чизбургер говядина', category: 'Бургер', weight: '260 г', price: '1 650 ₸', barcode: '', org: 'bahandi', org_title: 'Bahandi', status: 'restaurant', until: '24.08.2027', note: '', photos: [`${GCS_BAHANDI}/f997bcc586217ff3`] },
      { id: 'b2', name: 'Бургер курица', category: 'Бургер', weight: '240 г', price: '1 500 ₸', barcode: '', org: 'bahandi', org_title: 'Bahandi', status: 'restaurant', until: '24.08.2027', note: '', photos: [`${GCS_BAHANDI}/e3f7304e24191886`] },
      { id: 'b3', name: 'Картофель фри', category: 'Қосымша', weight: '100 г', price: '750 ₸', barcode: '', org: 'bahandi', org_title: 'Bahandi', status: 'restaurant', until: '24.08.2027', note: '', photos: [`${GCS_BAHANDI}/d3b9977f70b543ae`] },
      { id: 'b4', name: 'Томатный кетчуп Heinz', category: 'Қосымша', weight: '25 г', price: '200 ₸', barcode: '', org: 'bahandi', org_title: 'Bahandi', status: 'none', until: '', note: 'Өндірушісі ҚМДБ базасында жоқ.', photos: [`${GCS_BAHANDI}/6e137d123935f805`] },
    ],
    categories: ['Бургер', 'Комбо', 'Сусын', 'Қосымша'],
    desc: ['Bahandi — 2015 жылы ашылған қазақстандық бургерхана желісі. Мейрамхана қызметі ҚМДБ «Халал Даму» сертификатымен расталған (24.08.2027 дейін).'],
    fields: [
      { group: 'Негізгі мәлімет', name: 'Заңды атауы', value: '«ABDURAZZAK» ЖШС' },
      { group: 'Негізгі мәлімет', name: 'Құрылған жылы', value: '2015' },
      { group: 'Негізгі мәлімет', name: 'Филиал саны', value: '11 қалада 87 мекенжай' },
    ],
    conflicts: ['Бөлек сатылатын 3 тұздығының қаптамасында Heinz деп тұр. Heinz ҚМДБ базасынан табылмады.'],
    faq: [
      { q: 'Тұздықтар халал ма?', a: 'Бөлек сатылатын Heinz тұздықтары ҚМДБ базасында жоқ.' },
      { q: 'Қай сусын сертификатталған?', a: 'Компот Bahandi және «Айс» айраны расталған.' },
    ],
    branches: [
      { id: '18907#0', name: 'Абай даңғ., 44', city: 'Алматы', address: 'Алматы, Абай даңғ., 44', lat: 43.2389, lon: 76.9154 },
      { id: '18907#1', name: 'Достық даңғ., 105', city: 'Алматы', address: 'Алматы, Достық даңғ., 105', lat: 43.235, lon: 76.956 },
    ],
    suggestions: ['Тұздықтар халал ма?', 'Қай сусын сертификатталған?'],
    verified_at: '2026-12-30',
  };
}
