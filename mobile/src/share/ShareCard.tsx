import React, { useId } from 'react';
import { Text, View } from 'react-native';
import Svg, { Circle, Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { font } from '../theme/fonts';
import { colors } from '../theme/tokens';
import { Icon } from '../components/Icon';
import { t } from '../i18n';
import type { ShareData, ShareTone } from './shareStore';

// Бөлісу карточкасы 540×760 (3:4). s — масштаб (алдын ала көрініс 0.62, сурет үшін 1).
const L = colors.light;
export const CARD_W = 540, CARD_H = 760;
const GRAD: Record<ShareTone, [string, string]> = {
  halal: [L.brandPrimaryDark, L.brandPrimary],
  warn: [L.warnFg, L.warnIcon],
  expired: [L.expiredFg, L.expiredIcon],
  revoked: [L.haramFg, L.haramSolid],
};
const ICON_COLOR: Record<ShareTone, string> = {
  halal: L.brandPrimary,
  warn: L.warnFg,
  expired: L.expiredFg,
  revoked: L.haramSolid,
};

export function ShareCard({ d, s = 1, bot = '@halaldamu_bot' }: { d: ShareData; s?: number; bot?: string }) {
  const gradId = `shareg${useId().replace(/\W/g, '')}`;
  const [g0, g1] = GRAD[d.tone];
  const W = CARD_W * s, H = CARD_H * s;
  const status = d.tone === 'halal' ? t('share.statusHalal') : d.tone === 'warn' ? t('share.statusSoon') : d.tone === 'revoked' ? t('share.statusRevoked') : t('share.statusExpired');
  const statusSub = d.tone === 'halal' ? t('card.halalSub') : d.tone === 'warn' ? t('share.soonSub') : d.tone === 'revoked' ? t('share.revokedSub') : t('share.expiredSub');
  const big = d.tone === 'halal' ? 56 : d.tone === 'warn' ? 40 : 34;
  const sh = (blur: number, y: number, a: number) => ({ boxShadow: `0px ${y * s}px ${blur * s}px rgba(0,0,0,${a})` } as never);
  return (
    <View collapsable={false} style={{ width: W, height: H, borderRadius: 36 * s, overflow: 'hidden' }}>
      <Svg width={W} height={H} style={{ position: 'absolute', left: 0, top: 0 }}>
        <Defs>
          <LinearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor={g0} /><Stop offset="1" stopColor={g1} />
          </LinearGradient>
        </Defs>
        <Rect x={0} y={0} width={W} height={H} fill={`url(#${gradId})`} />
        <Circle cx={(380 + 165) * s} cy={(-120 + 165) * s} r={165 * s} fill="#fff" fillOpacity={0.1} />
        <Circle cx={(-110 + 150) * s} cy={(420 + 150) * s} r={150 * s} fill="#fff" fillOpacity={0.08} />
        <Circle cx={(300 + 100) * s} cy={(520 + 100) * s} r={100 * s} fill="#fff" fillOpacity={0.06} />
      </Svg>
      {/* Бренд + күні */}
      <View style={{ position: 'absolute', left: 36 * s, top: 34 * s, height: 40 * s, flexDirection: 'row', alignItems: 'center', gap: 10 * s }}>
        <View style={{ width: 40 * s, height: 40 * s, borderRadius: 999, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="shield22" color={L.brandPrimary} size={22 * s} />
        </View>
        <Text style={{ fontFamily: font.semibold, fontSize: 20 * s, color: '#fff' }}>Halal ma?</Text>
      </View>
      <Text style={{ position: 'absolute', right: 36 * s, top: 44 * s, fontFamily: font.regular, fontSize: 15 * s, lineHeight: 18 * s, color: '#fff', opacity: 0.85 }}>{d.date}</Text>
      {/* Статус */}
      <View style={{ position: 'absolute', left: 36 * s, top: 104 * s, flexDirection: 'row', alignItems: 'center', gap: 16 * s }}>
        <View style={[{ width: 88 * s, height: 88 * s, borderRadius: 999, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }, sh(20, 6, 0.25)]}>
          {d.tone === 'halal' ? <Icon name="shield48" color={ICON_COLOR.halal} size={48 * s} /> : <Icon name={d.tone === 'warn' ? 'clock' : 'alert'} color={ICON_COLOR[d.tone]} size={48 * s} />}
        </View>
        <View style={{ gap: 6 * s }}>
          <Text style={{ fontFamily: font.semibold, fontSize: big * s, lineHeight: 68 * s, letterSpacing: 4 * s, color: '#fff' }}>{status}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 15 * s, lineHeight: 18 * s, color: '#fff', opacity: 0.9 }}>{statusSub}</Text>
        </View>
      </View>
      {/* Өнім картасы */}
      <View style={[{ position: 'absolute', left: 24 * s, top: 240 * s, width: 492 * s, padding: 20 * s, gap: 14 * s, borderRadius: 30 * s, backgroundColor: '#fff' }, sh(30, 12, 0.22)]}>
        <View style={{ height: 160 * s, borderRadius: 22 * s, backgroundColor: L.halalBg, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="image48" color={L.brandPrimary} size={48 * s} />
        </View>
        <View style={{ gap: 2 * s }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 28 * s, lineHeight: 34 * s, color: L.textPrimary }}>{d.title}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 16 * s, lineHeight: 19 * s, color: L.textSecondary }}>{d.sub}</Text>
        </View>
        <View style={{ height: 1 * s, backgroundColor: L.borderDefault }} />
        <View style={{ gap: 6 * s }}>
          {d.lines.map((l) => (
            <Text key={l.label} style={{ fontSize: 16 * s, lineHeight: 19 * s, color: L.textPrimary, fontFamily: font.regular }}>
              <Text style={{ fontFamily: font.semibold }}>{l.label} </Text>{l.value}
            </Text>
          ))}
        </View>
      </View>
      {/* Төменгі жол: QR + бот */}
      <View style={{ position: 'absolute', left: 36 * s, top: 656 * s, flexDirection: 'row', alignItems: 'center', gap: 16 * s }}>
        <View style={{ width: 84 * s, height: 84 * s, borderRadius: 16 * s, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="qr" color={L.textPrimary} size={56 * s} />
        </View>
        <View style={{ gap: 3 * s }}>
          <Text style={{ fontFamily: font.regular, fontSize: 15 * s, lineHeight: 18 * s, color: '#fff', opacity: 0.9 }}>{t('share.again')}</Text>
          <Text style={{ fontFamily: font.semibold, fontSize: 24 * s, lineHeight: 29 * s, color: '#fff' }}>{bot}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 13 * s, lineHeight: 16 * s, color: '#fff', opacity: 0.85 }}>{t('share.botHint')}</Text>
        </View>
      </View>
    </View>
  );
}
