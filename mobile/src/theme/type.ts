import { font } from './fonts';

// Бірыңғай мәтін стандарты (қаріпі fonts.ts ішінде). Жаңа экранда тек осы өлшемдерді қолданыңыз.
export const type = {
  display: { fontFamily: font.semibold, fontSize: 22, lineHeight: 28 }, // бренд, аватар
  title: { fontFamily: font.semibold, fontSize: 18, lineHeight: 24 },   // экран тақырыбы
  heading: { fontFamily: font.semibold, fontSize: 15, lineHeight: 20 }, // карточка атауы
  body: { fontFamily: font.regular, fontSize: 14, lineHeight: 20 },     // негізгі мәтін
  bodyStrong: { fontFamily: font.semibold, fontSize: 14, lineHeight: 20 }, // түймелер, тізім атауы
  label: { fontFamily: font.regular, fontSize: 12, lineHeight: 16 },    // қосымша мәтін
  labelStrong: { fontFamily: font.semibold, fontSize: 12, lineHeight: 16 }, // чип, белгі
  chat: { fontFamily: font.regular, fontSize: 16, lineHeight: 24 },   // чат: пайдаланушы мен жауап бірдей
  chatStrong: { fontFamily: font.semibold, fontSize: 16, lineHeight: 24 },
  menu: { fontFamily: font.regular, fontSize: 17, lineHeight: 22 },
  micro: { fontFamily: font.regular, fontSize: 11, lineHeight: 14 },
} as const;
