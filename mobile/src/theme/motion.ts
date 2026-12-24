import { Easing, FadeIn, FadeOut, Keyframe } from 'react-native-reanimated';

// Қимыл ережесі (Патша, 2026-12-24): байсалды, жылдам, жеңіл.
// Серіппе, секіру, нөлден үлкейіп шығу жоқ: зат орнында көрінеді, ең көбі 6 dp жылжиды.
export const EASE = Easing.out(Easing.cubic);
export const QUICK = 150;

const rise = (dy: number) => new Keyframe({
  0: { opacity: 0, transform: [{ translateY: dy }] },
  100: { opacity: 1, transform: [{ translateY: 0 }], easing: EASE },
}).duration(QUICK);

export const fromBelow = rise(6);   // «+» мәзірі: жазу жолағынан жоғары
export const fromAbove = rise(-6);  // ⋯ мәзірі: басылған жерден төмен
export const show = FadeIn.duration(QUICK);
export const hide = FadeOut.duration(100);

/** Басылған түйме кішіреймейді, тек сәл күңгірттенеді. */
export const dimmed = (pressed: boolean) => (pressed ? 0.6 : 1);
