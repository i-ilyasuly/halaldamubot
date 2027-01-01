import { font } from './fonts';

// Halal Damu Design System v2.0 — Google M3 × Gemini 8 сатылы бүтін шкаласы:
// 11 · 12 · 13 · 14 · 15 · 16 · 18 · 22 px | Жол биіктігі 2pt/4pt торында | Тек 3 салмақ (400 / 500 / 600).
export const type = {
  display:        { fontFamily: font.semibold, fontSize: 22, lineHeight: 28, letterSpacing: -0.3 }, // Мекеме атауы, аватар, мәзір логотипі
  title:          { fontFamily: font.semibold, fontSize: 18, lineHeight: 24, letterSpacing: -0.2 }, // Экран/парақ тақырыбы, StatCard саны
  chat:           { fontFamily: font.regular,  fontSize: 16, lineHeight: 24, letterSpacing: -0.1 }, // Чат жауабы, көпіршік, енгізу өрісі
  chatStrong:     { fontFamily: font.semibold, fontSize: 16, lineHeight: 24, letterSpacing: -0.1 }, // Чаттағы қою мәтін және бренд сілтемесі
  callout:        { fontFamily: font.regular,  fontSize: 15, lineHeight: 20, letterSpacing: -0.1 }, // Барлық іздеу жолақтары (Карта, Өнімдер, Мәзір)
  calloutMedium:  { fontFamily: font.medium,   fontSize: 15, lineHeight: 20, letterSpacing: -0.1 }, // Мәзір қатарлары, орташа екпінді әрекет
  menu:           { fontFamily: font.medium,   fontSize: 15, lineHeight: 20, letterSpacing: -0.1 }, // Мәзір қатарлары (calloutMedium синонимі)
  heading:        { fontFamily: font.semibold, fontSize: 15, lineHeight: 20, letterSpacing: -0.1 }, // Карточка тақырыбы, негізгі CTA батырмалар
  body:           { fontFamily: font.regular,  fontSize: 14, lineHeight: 20, letterSpacing: 0 },    // Баптау қатарлары, сипаттама, негізгі мәтін
  bodyMedium:     { fontFamily: font.medium,   fontSize: 14, lineHeight: 20, letterSpacing: 0 },    // Орташа салмақты қатар мәтіні
  bodyStrong:     { fontFamily: font.semibold, fontSize: 14, lineHeight: 20, letterSpacing: 0 },    // Карточка батырмалары (2GIS/Бөлісу), тауар атауы
  footnote:       { fontFamily: font.regular,  fontSize: 13, lineHeight: 18, letterSpacing: 0 },    // ↳ Жалғастыру сұрақтары, куәлік жолағы, қосалқы жол
  footnoteMedium: { fontFamily: font.medium,   fontSize: 13, lineHeight: 18, letterSpacing: 0 },    // Карта сүзгі чиптері, төменгі табтар, бөлім бастауы
  footnoteStrong: { fontFamily: font.semibold, fontSize: 13, lineHeight: 18, letterSpacing: 0 },    // Сегмент табтар, «Мекемеге өту →», кіші батырмалар
  label:          { fontFamily: font.regular,  fontSize: 12, lineHeight: 16, letterSpacing: 0.1 },  // Қосымша мета-ақпарат, дереккөз
  labelMedium:    { fontFamily: font.medium,   fontSize: 12, lineHeight: 16, letterSpacing: 0.1 },  // Шағын тауар карточкасының атауы
  labelStrong:    { fontFamily: font.semibold, fontSize: 12, lineHeight: 16, letterSpacing: 0.1 },  // Мәртебе белгілері (Status), топ тақырыпшасы, санат
  micro:          { fontFamily: font.regular,  fontSize: 11, lineHeight: 14, letterSpacing: 0.1 },  // Салмақ/көлем, қашықтық пен мерзім, BETA
  microStrong:    { fontFamily: font.semibold, fontSize: 11, lineHeight: 14, letterSpacing: 0.1 },  // Ұсақ екпінді белгілер мен сандар
} as const;
