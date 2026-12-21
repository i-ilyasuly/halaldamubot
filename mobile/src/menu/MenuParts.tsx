import React from 'react';
import { Image, Pressable, Text, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { Icon, IconName } from '../components/Icon';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { t, Key } from '../i18n';

export function Dim({ onPress }: { onPress?: () => void }) {
  const { c } = useTheme();
  return <Pressable onPress={onPress} style={{ position: 'absolute', inset: 0, backgroundColor: c.bgOverlay, opacity: 0.5 }} />;
}

export type MenuAction = 'copy' | 'share' | 'save' | 'up' | 'down' | 'report';
const ITEMS: { a: MenuAction; icon: IconName; key: Key }[] = [
  { a: 'copy', icon: 'copy', key: 'menu.copy' },
  { a: 'share', icon: 'share', key: 'menu.share' },
  { a: 'save', icon: 'bookmark', key: 'menu.save' },
  { a: 'up', icon: 'up', key: 'menu.good' },
  { a: 'down', icon: 'down', key: 'menu.bad' },
];

// Figma «Context menu»: 250 енді, bg/surface, 1px border, r18, pad 6, gap 2; жол 44 биік.
export function ContextMenu({ onPick }: { onPick: (a: MenuAction) => void }) {
  const { c } = useTheme();
  const row = (a: MenuAction, icon: IconName, label: string, color: string, iconColor: string) => (
    <Pressable key={a} onPress={() => onPick(a)} accessibilityRole="menuitem"
      style={{ height: 44, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <Icon name={icon} color={iconColor} size={18} />
      <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, color }}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={{ width: 250, paddingVertical: 6, gap: 2, borderRadius: 18, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface }}>
      {ITEMS.map((i) => row(i.a, i.icon, t(i.key), c.textPrimary, i.a === 'save' ? c.textPrimary : c.textSecondary))}
      <View style={{ height: 1, backgroundColor: c.borderDefault }} />
      {row('report', 'flag', t('card.report'), c.feedbackNegative, c.feedbackNegative)}
    </View>
  );
}

// Figma «Саусақ» + «Hint»: тек басып тұру кезінде (демо/көрсету күйі).
export function HoldFx() {
  const { c } = useTheme();
  return (
    <>
      <View style={{ position: 'absolute', left: 170, top: 354, width: 64, height: 64, borderRadius: 999, opacity: 0.35, backgroundColor: c.brandPrimary, borderWidth: 2, borderColor: c.brandPrimary }} />
      <View style={{ position: 'absolute', left: 130, top: 426, height: 32, paddingHorizontal: 12, borderRadius: 999, backgroundColor: c.bgOverlay, justifyContent: 'center' }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 12, lineHeight: 16, color: '#ffffff' }}>{t('menu.hold')}</Text>
      </View>
    </>
  );
}

const REASONS: Key[] = ['rep.r1', 'rep.r2', 'rep.r3', 'rep.r4'];

// Figma «Report sheet»: төменгі бет, r28, pad 10/20/28/20, gap 14.
export function ReportSheet({ onCancel, onSubmit, initial = 0 }: { onCancel: () => void; onSubmit: (reason: number, comment: string) => void; initial?: number }) {
  const { c } = useTheme();
  const [sel, setSel] = React.useState(initial);
  const [comment, setComment] = React.useState('');
  return (
    <View style={{ position: 'absolute', left: 0, right: 0, bottom: 0, backgroundColor: c.bgBase, borderTopLeftRadius: 28, borderTopRightRadius: 28, paddingTop: 10, paddingHorizontal: 20, paddingBottom: 28, gap: 14 }}>
      <View style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 999, backgroundColor: c.borderStrong }} />
      <View style={{ gap: 4 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>{t('card.report')}</Text>
        <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{t('rep.sub')}</Text>
      </View>
      <View style={{ gap: 8 }}>
        {REASONS.map((k, i) => {
          const on = i === sel;
          return (
            <Pressable key={k} onPress={() => setSel(i)} accessibilityRole="radio" accessibilityState={{ selected: on }}
              style={{ height: 48, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 12, borderRadius: 14, borderWidth: 1, borderColor: on ? c.brandPrimary : c.borderDefault, backgroundColor: on ? c.brandSoft : c.bgSurface }}>
              <View style={{ width: 20, height: 20, borderRadius: 999, borderWidth: 2, borderColor: on ? c.brandPrimary : c.borderStrong, backgroundColor: c.bgBase, alignItems: 'center', justifyContent: 'center' }}>
                {on ? <View style={{ width: 10, height: 10, borderRadius: 999, backgroundColor: c.brandPrimary }} /> : null}
              </View>
              <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary }}>{t(k)}</Text>
            </Pressable>
          );
        })}
      </View>
      <View style={{ height: 64, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface }}>
        <TextInput value={comment} onChangeText={setComment} multiline placeholder={t('rep.comment')} placeholderTextColor={c.textTertiary}
          style={{ padding: 0, fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary, outlineStyle: 'none' as never }} />
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <OutlineButton label={t('rep.cancel')} onPress={onCancel} flex={173.5} />
        <PrimaryButton label={t('rep.send')} onPress={() => onSubmit(sel, comment)} flex={171.5} />
      </View>
    </View>
  );
}

// Figma «Ұзақ басу» кадрларындағы жауап (демо/салыстыру үшін): тақырып + статус + мәліметтер + бос аймақ.
export function LegacyAnswer({ highlight }: { highlight: boolean }) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 12, ...(highlight ? { padding: 12, borderRadius: 18, backgroundColor: c.bubbleUser } : {}) }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 20, lineHeight: 26, color: c.textPrimary }}>Рахат шоколады</Text>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: c.halalBg }}>
        <View style={{ width: 36, height: 36, borderRadius: 999, backgroundColor: c.halalFg, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="ok" color={c.halalBg} />
        </View>
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 16, lineHeight: 22, color: c.halalFg }}>{t('card.halal')}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.halalFg }}>{t('card.halalSub')}</Text>
        </View>
      </View>
      <View style={{ gap: 8 }}>
        {[['Сертификат', '№ 0451-KZ'], ['Жарамдылығы', '31.12.2027 дейін']].map(([a, b]) => (
          <View key={a} style={{ flexDirection: 'row', gap: 8 }}>
            <Text style={{ width: 110, fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: c.textSecondary }}>{a}</Text>
            <Text style={{ flex: 1, fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: c.textPrimary }}>{b}</Text>
          </View>
        ))}
      </View>
      <View style={{ height: 70 }} />
    </View>
  );
}

export type PlusAction = 'cam' | 'gal' | 'file';
// Figma «Фото жүктеу мәзірі»: 236 енді, r24, pad 8, gap 2, көлеңке; жол 220×52 r16, ақпарат 15 SemiBold + 12 Regular.
export function PlusMenu({ onPick, highlight }: { onPick: (a: PlusAction) => void; highlight?: PlusAction }) {
  const { c } = useTheme();
  const rows: { a: PlusAction; icon: IconName; k: Key; s: Key }[] = [
    { a: 'cam', icon: 'cam24', k: 'plus.cam', s: 'plus.camSub' },
    { a: 'gal', icon: 'gal24', k: 'plus.gal', s: 'plus.galSub' },
    { a: 'file', icon: 'file24', k: 'plus.file', s: 'plus.fileSub' },
  ];
  return (
    <View style={{ width: 236, padding: 8, gap: 2, borderRadius: 24, backgroundColor: c.bgBase, borderWidth: c.bgBase === '#ffffff' ? 0 : 1, borderColor: c.borderDefault,
      shadowColor: '#000', shadowOpacity: 0.16, shadowRadius: 24, shadowOffset: { width: 0, height: 8 }, elevation: 12 }}>
      {rows.map((r) => (
        <Pressable key={r.a} onPress={() => onPick(r.a)} accessibilityRole="menuitem"
          style={({ pressed }) => ({ width: 220, height: 52, borderRadius: 16, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 14, backgroundColor: pressed || highlight === r.a ? c.brandSoft : 'transparent' })}>
          <Icon name={r.icon} color={r.a === 'gal' ? c.brandPrimary : c.textPrimary} size={24} />
          <View style={{ gap: 1 }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 15, color: c.textPrimary }}>{t(r.k)}</Text>
            <Text style={{ fontFamily: font.regular, fontSize: 12, color: c.textSecondary }}>{t(r.s)}</Text>
          </View>
        </Pressable>
      ))}
    </View>
  );
}

// Тіркелген фото эскиздері: 72×72, r16, оң жақ жоғарыда жабу (×) түймесі.
export function PhotoStrip({ uris, onRemove }: { uris: string[]; onRemove: (i: number) => void }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'flex-end', gap: 8, paddingTop: 10 }}>
      {uris.map((u, i) => (
        <View key={u + i} style={{ width: 72, height: 72 }}>
          <Image source={{ uri: u }} style={{ width: 72, height: 72, borderRadius: 16, backgroundColor: c.bgSurface2 }} />
          <Pressable onPress={() => onRemove(i)} accessibilityLabel="remove" hitSlop={6}
            style={{ position: 'absolute', right: -6, top: -10, width: 22, height: 22, borderRadius: 11, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="close" color={c.textPrimary} size={12} />
          </Pressable>
        </View>
      ))}
    </View>
  );
}
