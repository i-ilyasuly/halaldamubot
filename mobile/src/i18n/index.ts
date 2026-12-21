import { getLocales } from 'expo-localization';

export type Lang = 'kk' | 'ru';

const dict = {
  kk: {
    'chat.greeting': 'Сәлем! Не тексереміз?',
    'chat.subtitle': 'Өнім атын жазыңыз, штрих-кодты сканерлеңіз немесе суретке түсіріңіз',
    'chat.placeholder': 'Сұрай беріңіз...',
    'chat.checking': 'ҚМДБ базасын тексеруде…',
    'chat.error': 'Қосылу мүмкін болмады. Интернетті тексеріп, қайта көріңіз.',
    'chat.notFound': 'ҚМДБ базасынан табылмады. Атауын басқаша жазып көріңіз.',
    'chat.example1': 'Рахат шоколады халал ма?',
    'chat.example2': 'E471 қоспасы не?',
    'chat.example3': 'Жақын халал кафелер',
    'chat.example4': 'Сертификатты тексеру',
    'tab.chat': 'ЖИ-чат',
    'tab.scanner': 'Сканер',
    'tab.places': 'Мекемелер',
    'card.report': 'Қате туралы хабарлау',
    'card.halal': 'Халал',
    'card.halalSub': 'ҚМДБ сертификатымен расталған',
    'card.validUntil': 'Сертификат {d} дейін жарамды.',
    'card.soon': 'Мерзімі таяу · {n} күн қалды',
    'card.soonSub': 'Сертификат {d} күні аяқталады',
    'card.soonAdvice': '30 күн ішінде аяқталатын сертификаттар осылай белгіленеді.',
    'card.remind': 'Еске салу',
    'card.expired': 'Мерзімі аяқталған',
    'card.expiredSub': 'Сертификат {d} күні аяқталған',
    'card.expiredAdvice': 'Қазір халал деп айта алмаймыз. Өндірушіден жаңа сертификатты сұраңыз.',
    'card.revoked': 'Қара тізімде · сатып алмаңыз',
    'card.revokedSub': 'Бренд ҚМДБ ескерту тізімінде',
    'card.revokedBtn': 'ҚМДБ хабарламасы',
    'card.unknown': 'Мәртебесі белгісіз',
    'card.unknownSub': 'ҚМДБ базасында нақты мәлімет жоқ',
    'card.unknownAdvice': 'Өндірушіден сертификатты сұраңыз.',
    'card.haramAdd': 'Харам қоспа табылды',
    'card.haramAddSub': 'Құрамында {c} бар',
    'card.doubt': 'Күмәнді E-қоспа',
    'card.doubtSub': '{c} шығу тегі анықталмаған',
    'card.doubtAdvice': 'Өндірушіден шығу тегін нақтылаңыз немесе ҚМДБ-ға сұрау жіберіңіз.',
    'card.askQmdb': 'ҚМДБ-ға сұрау',
    'card.aboutAdd': 'Қоспа туралы',
    'card.company': 'Компания',
    'card.additive': 'Қоспа',
    'scan.searching': 'Іздеп жатыр...',
    'scan.halal': 'Халал',
    'scan.soon': 'Таяу',
    'scan.soonLong': 'Мерзімі таяу',
    'scan.expired': 'Мерзімі өткен',
    'scan.notFound': 'Базада жоқ',
    'scan.needCamera': 'Штрих-кодты сканерлеу үшін камераға рұқсат беріңіз',
    'scan.allow': 'Рұқсат беру',
  },
  // Figma-да тек қазақша бар; орысша мәтіндер — ҰСЫНЫС (Патша бекітуі керек).
  ru: {
    'chat.greeting': 'Привет! Что проверим?',
    'chat.subtitle': 'Напишите название продукта, отсканируйте штрих-код или сфотографируйте',
    'chat.placeholder': 'Спрашивайте...',
    'chat.checking': 'Проверяем базу ДУМК…',
    'chat.error': 'Не удалось подключиться. Проверьте интернет и повторите.',
    'chat.notFound': 'В базе ДУМК не найдено. Попробуйте написать иначе.',
    'chat.example1': 'Шоколад «Рахат» халяль?',
    'chat.example2': 'Что такое добавка E471?',
    'chat.example3': 'Халяльные кафе рядом',
    'chat.example4': 'Проверить сертификат',
    'tab.chat': 'ИИ-чат',
    'tab.scanner': 'Сканер',
    'tab.places': 'Заведения',
    'card.report': 'Сообщить об ошибке',
    'card.halal': 'Халяль',
    'card.halalSub': 'Подтверждено сертификатом ДУМК',
    'card.validUntil': 'Сертификат действует до {d}.',
    'card.soon': 'Срок истекает · осталось {n} дн.',
    'card.soonSub': 'Сертификат заканчивается {d}',
    'card.soonAdvice': 'Так отмечаются сертификаты, срок которых истекает в течение 30 дней.',
    'card.remind': 'Напомнить',
    'card.expired': 'Срок истёк',
    'card.expiredSub': 'Сертификат закончился {d}',
    'card.expiredAdvice': 'Сейчас мы не можем назвать это халяль. Запросите у производителя новый сертификат.',
    'card.revoked': 'В чёрном списке · не покупайте',
    'card.revokedSub': 'Бренд в списке предупреждений ДУМК',
    'card.revokedBtn': 'Уведомление ДУМК',
    'card.unknown': 'Статус неизвестен',
    'card.unknownSub': 'В базе ДУМК нет точных сведений',
    'card.unknownAdvice': 'Запросите сертификат у производителя.',
    'card.haramAdd': 'Найдена харам-добавка',
    'card.haramAddSub': 'В составе есть {c}',
    'card.doubt': 'Сомнительная E-добавка',
    'card.doubtSub': 'Происхождение {c} не установлено',
    'card.doubtAdvice': 'Уточните у производителя происхождение или отправьте запрос в ДУМК.',
    'card.askQmdb': 'Запрос в ДУМК',
    'card.aboutAdd': 'О добавке',
    'card.company': 'Компания',
    'card.additive': 'Добавка',
    'scan.searching': 'Ищем...',
    'scan.halal': 'Халяль',
    'scan.soon': 'Скоро',
    'scan.soonLong': 'Срок истекает',
    'scan.expired': 'Срок истёк',
    'scan.notFound': 'Нет в базе',
    'scan.needCamera': 'Разрешите доступ к камере для сканирования штрих-кода',
    'scan.allow': 'Разрешить',
  },
} as const;

export type Key = keyof typeof dict.kk;

export function detectLang(): Lang {
  const code = getLocales()[0]?.languageCode;
  return code === 'ru' ? 'ru' : 'kk';
}

let current: Lang = detectLang();
export const setLang = (l: Lang) => { current = l; };
export const getLang = () => current;
export const t = (k: Key, vars?: Record<string, string | number>): string => {
  let s: string = dict[current][k];
  if (vars) for (const [n, v] of Object.entries(vars)) s = s.split(`{${n}}`).join(String(v));
  return s;
};
