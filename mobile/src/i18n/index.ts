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
export const t = (k: Key): string => dict[current][k];
