import type { IconName } from '../components/Icon';
import { Tint, TINTS } from './tiles';
import { useTheme } from './useTheme';

// Әр түстің бір мағынасы бар (Патша, 2026-12-28: «лайықты жерге лайықты түстермен»): жасыл — дұрыс, бөлісу; көк — құжат, көшіру,
// менің орным; қызыл — тек жою/қауіп; қызғылт сары — өзгерту, ескерту, қате хабарлау; сары — сақтау, кеңес, жарық;
// көгілдір — камера, орын белгісі; күлгін — галерея, бекіту. Мұнда жоғы (жебелер, іздеу, жабу) мәтіннің түсімен қалады.
const HUE: Partial<Record<IconName, Tint>> = {
  share: 'green', newchat: 'green', up: 'green', ok: 'green', map: 'green', list: 'green', zoomin: 'green', zoomout: 'green',
  copy: 'blue', file24: 'blue', locate: 'blue',
  trash: 'red',
  pencil: 'orange', down: 'orange', alert: 'orange', wifioff: 'orange', flag: 'orange',
  bookmark: 'amber', lamp: 'amber', bolt: 'amber',
  cam24: 'teal', pin: 'teal', gal24: 'violet', pinned: 'violet',
};
/** Иконканың өз түсі; ондай түсі болмаса, `other`. */
export function useHue(): (name: IconName, other: string) => string {
  const { scheme } = useTheme();
  return (name, other) => { const tint = HUE[name]; return tint ? TINTS[scheme][tint] : other; };
}
