import { createContext, useContext } from 'react';
import { usePrefs } from '../prefs';
import { sizesAt } from './answerStyle';

/** «Көрініс» бетіндегі үлгі: жүгірткіні сүйреп жатқанда өлшем сақталмай тұрып-ақ көрінеді. */
export const TrySize = createContext<number | null>(null);
/** Чат мәтінінің стильдері: пайдаланушы таңдаған өлшемде. */
export function useTextSize() {
  const own = useContext(TrySize), saved = usePrefs().textSize;
  return sizesAt(own ?? saved);
}
