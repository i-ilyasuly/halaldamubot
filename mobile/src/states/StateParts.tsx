import React from 'react';
import { Text, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { Icon } from '../components/Icon';
import { toneColors } from '../components/AnswerCard';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { t } from '../i18n';

function IconCircle({ children }: { children: React.ReactNode }) {
  const { c } = useTheme();
  return <View style={{ width: 72, height: 72, borderRadius: 999, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>{children}</View>;
}

// Figma «1 · Нәтиже жоқ»: Content 361 (gap 16): Empty state + Tips + 2 түйме.
export function NoResult({ query, onScan, onReport }: { query: string; onScan?: () => void; onReport?: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ width: 361, gap: 16, alignItems: 'center' }}>
      <View style={{ paddingHorizontal: 16, gap: 10, alignItems: 'center' }}>
        <IconCircle><Icon name="search" color={c.textSecondary} /></IconCircle>
        <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary, textAlign: 'center' }}>{t('st.noneTitle')}</Text>
        <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary, textAlign: 'center' }}>{t('st.noneText', { q: query })}</Text>
      </View>
      <View style={{ alignSelf: 'stretch', backgroundColor: c.bgSurface, borderRadius: 14, paddingVertical: 12, paddingHorizontal: 14, gap: 6 }}>
        {(['st.tip1', 'st.tip2', 'st.tip3'] as const).map((k) => (
          <Text key={k} style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{t(k)}</Text>
        ))}
      </View>
      <View style={{ alignSelf: 'stretch' }}><PrimaryButton label={t('st.scan')} onPress={onScan} /></View>
      <View style={{ alignSelf: 'stretch' }}><OutlineButton label={t('card.report')} onPress={onReport} /></View>
    </View>
  );
}

// Figma «Offline banner»: warn фон, r14, pad 12×14, gap 10.
export function OfflineBanner() {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: c.warnBg }}>
      <Icon name="wifioff" color={c.warnFg} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 15, lineHeight: 22, color: c.warnFg }}>{t('st.offTitle')}</Text>
        <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.warnFg }}>{t('st.offSub')}</Text>
      </View>
    </View>
  );
}

// Figma «Failed» + «Btns»: «Жіберілмеді…» жолы және Қайталау / Офлайн іздеу.
export function FailedBlock({ onRetry, onOffline }: { onRetry?: () => void; onOffline?: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 14 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: c.bgSurface }}>
        <Icon name="alert" color={c.feedbackNegative} size={18} />
        <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textPrimary }}>{t('st.failed')}</Text>
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <PrimaryButton label={t('st.retry')} onPress={onRetry} flex={175.5} />
        <OutlineButton label={t('st.offSearch')} onPress={onOffline} flex={177.5} />
      </View>
    </View>
  );
}

// Figma «Error»: expired тоны, r18, pad 14, gap 10.
export function ErrorCard({ onRetry, onReport }: { onRetry?: () => void; onReport?: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ padding: 14, gap: 10, borderRadius: 18, backgroundColor: c.expiredBg }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, height: 22 }}>
        <Icon name="alert" color={c.feedbackNegative} />
        <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: c.expiredFg }}>{t('st.errTitle')}</Text>
      </View>
      <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.expiredFg }}>{t('st.errText')}</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <PrimaryButton label={t('st.retry')} onPress={onRetry} flex={161.5} />
        <OutlineButton label={t('st.report')} onPress={onReport} flex={163.5} />
      </View>
    </View>
  );
}

// Figma «6 · Базада жоқ»: unknown тонды баннер + кеңес + 3 қадам түймесі.
export function NotInDb({ query, onScan, onAsk, onRetype }: { query: string; onScan?: () => void; onAsk?: () => void; onRetype?: () => void }) {
  const { c } = useTheme();
  const { bg, fg } = toneColors(c, 'unknown');
  return (
    <View style={{ gap: 14 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: bg }}>
        <View style={{ width: 36, height: 36, borderRadius: 999, backgroundColor: fg, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="help" color={bg} />
        </View>
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: fg }}>{t('st.ndTitle')}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: fg }}>{t('st.ndSub', { q: query })}</Text>
        </View>
      </View>
      <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{t('st.ndAdvice')}</Text>
      <View style={{ gap: 8 }}>
        <PrimaryButton label={t('st.ndScan')} onPress={onScan} />
        <OutlineButton label={t('st.ndAsk')} onPress={onAsk} />
        <OutlineButton label={t('st.ndRetype')} onPress={onRetype} />
      </View>
    </View>
  );
}

// Figma «3 · Skeleton»: «Сақталғандар» тізімі жүктелгенде.
export function SavedSkeleton() {
  const { c } = useTheme();
  const bar = (w: number, h: number, r = 8) => <View style={{ width: w, height: h, borderRadius: r, backgroundColor: c.bgSurface2 }} />;
  return (
    <View style={{ gap: 12 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>{t('st.saved')}</Text>
      {[0, 1, 2, 3, 4, 5].slice(0, 6).map((i) => (
        <View key={i} style={{ height: 72, borderRadius: 14, backgroundColor: c.bgSurface, padding: 12, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          {bar(48, 48, 14)}
          <View style={{ flex: 1, gap: 8 }}>{bar(160, 12)}{bar(110, 12)}</View>
          {bar(56, 22, 999)}
        </View>
      ))}
    </View>
  );
}

// Figma «5 · Камера рұқсаты»: 333 карта, r28, bg/base.
export function CameraDenied({ onSettings, onManual }: { onSettings?: () => void; onManual?: () => void }) {
  const { c } = useTheme();
  return (
    <View style={{ width: 333, borderRadius: 28, backgroundColor: c.bgBase, paddingVertical: 24, paddingHorizontal: 20, gap: 12, alignItems: 'center' }}>
      <IconCircle><Icon name="camoff" color={c.textSecondary} /></IconCircle>
      <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary, textAlign: 'center' }}>{t('st.camTitle')}</Text>
      <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary, textAlign: 'center' }}>{t('st.camText')}</Text>
      <View style={{ alignSelf: 'stretch', gap: 12, paddingTop: 0 }}>
        <PrimaryButton label={t('st.openSettings')} onPress={onSettings} />
        <OutlineButton label={t('st.manual')} onPress={onManual} />
      </View>
    </View>
  );
}
