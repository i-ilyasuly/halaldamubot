import React, { useEffect, useMemo, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { useReducedMotion, useSharedValue } from 'react-native-reanimated';
import { api, ApiItem } from '../api/client';
import { RichText, StreamingText } from '../chat/RichText';
import { toCardModel } from '../components/cardModel';
import { BUBBLE, BubbleText } from '../components/ChatThread';
import { Appear } from '../components/FadeIn';
import { Icon, IconName } from '../components/Icon';
import { t } from '../i18n';
import { rowAddress } from '../places/address';
import { ListCard } from '../places/ListCard';
import type { Finger } from '../snow/physics';
import { Snow } from '../snow/Snow';
import { useHue } from '../theme/hue';
import { SHADOW } from '../theme/shadow';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { Thinking } from '../thinking/Thinking';

// «Көрініс» бетіндегі шағын чат: Bahandi сұралып, жауап беріліп жатады (Патша, 2026-12-29). Нағыз чаттың өз бөлшектерінен
// құралған, сондықтан чат өзгерсе, үлгі де өзгереді. Мәртебесі ойдан жазылмайды: бет ашылғанда базадан қайта алынады.
type Company = Extract<ApiItem, { kind: 'company' }>;
let known: Company = { // 2026-12-28 күнгі дерек: интернет жоқта осы көрінеді
  kind: 'company', id: 'bahandi', title: '«Bahandi»', status: 'active', date_end: '24.08.2027', region: 'Қарағанды', address: 'Қарағанды, Бұқар Жырау даңғ., 53/8', lat: null, lon: null,
  image_url: 'https://halaldamu.kz/wp-content/uploads/2026/01/5f709d048001a342707213-1.png',
};
function useBahandi(): Company {
  const [it, setIt] = useState(known);
  useEffect(() => {
    let gone = false;
    api.search('Bahandi').then((r) => {
      const all = (r.items ?? []).filter((x): x is Company => x.kind === 'company' && /bahandi/i.test(x.title));
      const best = all.find((x) => x.status === 'active') ?? all.find((x) => x.status !== 'unknown');
      // Мекенжайы алынбайды: желінің жазбасында барлық қаладағы филиалы бір мәтінде тұр.
      if (best) known = { ...known, status: best.status, date_end: best.date_end, image_url: best.image_url || known.image_url };
      if (best && !gone) setIt(known);
    }).catch(() => {});
    return () => { gone = true; };
  }, []);
  return it;
}

const ASK = 1, THINK = 2, SAY = 3, CARD = 4;
const NOBODY: Finger = { on: false, x: 0, y: 0, vx: 0, vy: 0 };
const PAD = 14, HEAD = 54, BAR = 46;

function Knob({ icon, color, size = 18 }: { icon: IconName; color: string; size?: number }) {
  const { c } = useTheme();
  return <View style={{ width: 34, height: 34, borderRadius: 17, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}><Icon name={icon} color={color} size={size} /></View>;
}

export function Sample({ snow, run }: { snow: boolean; run: boolean }) {
  const { c, scheme } = useTheme();
  const hue = useHue();
  const still = useReducedMotion();
  const it = useBahandi();
  const kind = toCardModel(it).kind ?? 'none';
  const word = kind === 'expired' ? 'look.expired' : kind === 'stopped' || kind === 'none' ? 'look.stopped' : 'look.active';
  const html = `<p>${t(word, { d: it.date_end })}</p><p>Дереккөз: <a href="https://halaldamu.kz">${t('look.src')}</a></p>`;
  const [phase, setPhase] = useState(still ? CARD : 0);
  const [round, setRound] = useState(0);
  // Сұрақ, іздеу, жауап, карточка: нағыз чаттағыдай ретпен, бірақ тезірек.
  useEffect(() => {
    if (still) return;
    setPhase(0);
    const timers = [[350, ASK], [900, THINK], [2700, SAY]].map(([ms, p]) => setTimeout(() => setPhase(p), ms));
    return () => timers.forEach(clearTimeout);
  }, [round, still]);
  const [box, setBox] = useState({ w: 0, h: 0 });
  const [body, setBody] = useState(0); // жазу жолағының үстіндегі бөліктің биіктігі: мәтін ұлғайса, қар да жолақпен бірге төмендейді
  const finger = useSharedValue(NOBODY);
  const env = useMemo(() => ({ w: box.w, h: box.h, floor: HEAD + body, left: 12, right: box.w - 12, round: BAR / 2, dim: 0.8, fall: 11 }), [box, body]);

  const bubble = <View style={{ alignSelf: 'flex-end', maxWidth: '82%', borderRadius: BUBBLE.radius, backgroundColor: c.bubbleUser }}><BubbleText text={t('look.q')} /></View>;
  const card = <ListCard n={1} item={{ title: it.title, sub: rowAddress(it.address || it.region), kind, place: { image: it.image_url, until: it.date_end && kind !== 'stopped' ? t('place.until', { d: it.date_end }) : undefined } }} />;
  return (
    <Pressable onPress={() => setRound((n) => n + 1)} accessibilityRole="button" accessibilityLabel={t('look.again')}
      onLayout={(e) => { const { width: w, height: h } = e.nativeEvent.layout; setBox({ w, h }); }}
      style={{ borderRadius: 28, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgBase, overflow: 'hidden' }}>
      <View pointerEvents="none">
        <View style={{ height: HEAD, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <Knob icon="menu" color={c.iconMenu} />
          <View style={{ flex: 1 }} />
          <Knob icon={snow ? 'snow' : 'snowoff'} color={snow ? c.blue : c.textTertiary} />
          <Knob icon="newchat" color={hue('newchat', c.iconMenu)} />
        </View>
        <View onLayout={(e) => setBody(e.nativeEvent.layout.height)} style={{ paddingHorizontal: PAD, paddingBottom: 16 }}>
          {/* Биіктігі дайын жауаптікі: үлгі ойнап жатқанда астындағы батырмалар секірмейді. */}
          <View importantForAccessibility="no-hide-descendants" accessibilityElementsHidden style={{ opacity: 0, gap: 14 }}>{bubble}<RichText html={html} />{card}</View>
          <View key={round} style={{ position: 'absolute', left: PAD, right: PAD, top: 0, gap: 14 }}>
            {phase >= ASK ? <Appear on={!still}>{bubble}</Appear> : null}
            {phase === THINK ? <Appear><Thinking label={t('step.searchRun')} icon="base" /></Appear> : null}
            {phase >= SAY ? (still ? <RichText html={html} /> : <StreamingText html={html} live={false} onDone={() => setPhase(CARD)} />) : null}
            {phase >= CARD ? <Appear on={!still}>{card}</Appear> : null}
          </View>
        </View>
        <View style={{ height: BAR, marginHorizontal: 12, borderRadius: BAR / 2, backgroundColor: scheme === 'dark' ? c.bgSurface : c.bgBase, boxShadow: SHADOW.bar, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 7, gap: 9 }}>
          <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}><Icon name="plus" color={c.iconPlus} size={18} /></View>
          <Text numberOfLines={1} style={{ flex: 1, ...type.body, color: c.textTertiary }}>{t('chat.placeholder')}</Text>
          <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: c.halalBg, alignItems: 'center', justifyContent: 'center', opacity: 0.6 }}><Icon name="arrowup" color={c.halalFg} size={17} /></View>
        </View>
        <View style={{ height: 14 }} />
        {snow && box.h && body ? <Snow env={env} finger={finger} run={run} /> : null}
      </View>
    </Pressable>
  );
}
