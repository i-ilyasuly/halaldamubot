import React from 'react';
import { Image, Pressable, Text, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { useHue } from '../theme/hue';
import { Icon, IconName } from '../components/Icon';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { t, Key } from '../i18n';
import { SHADOW } from '../theme/shadow';
import { type } from '../theme/type';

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
  const hue = useHue();
  const row = (a: MenuAction, icon: IconName, label: string, color: string) => (
    <Pressable key={a} onPress={() => onPick(a)} accessibilityRole="menuitem"
      style={{ height: 38, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <Icon name={icon} color={hue(icon, color)} size={18} />
      <Text style={{ ...type.body, color }}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={{ width: 220, paddingVertical: 6, gap: 2, borderRadius: 18, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface }}>
      {ITEMS.map((i) => row(i.a, i.icon, t(i.key), c.textPrimary))}
      <View style={{ height: 1, backgroundColor: c.borderDefault }} />
      {row('report', 'flag', t('card.report'), c.feedbackNegative)}
    </View>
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
        <Text style={{ ...type.title, color: c.textPrimary }}>{t('card.report')}</Text>
        <Text style={{ ...type.label, color: c.textSecondary }}>{t('rep.sub')}</Text>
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
              <Text style={{ flex: 1, ...type.body, color: c.textPrimary }}>{t(k)}</Text>
            </Pressable>
          );
        })}
      </View>
      <View style={{ height: 64, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface }}>
        <TextInput selectionColor={c.select} cursorColor={c.brandSoftFg} selectionHandleColor={c.brandSoftFg} value={comment} onChangeText={setComment} multiline placeholder={t('rep.comment')} placeholderTextColor={c.textTertiary}
          style={{ padding: 0, ...type.body, color: c.textPrimary, outlineStyle: 'none' as never }} />
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <OutlineButton label={t('rep.cancel')} onPress={onCancel} flex={173.5} />
        <PrimaryButton label={t('rep.send')} onPress={() => onSubmit(sel, comment)} flex={171.5} />
      </View>
    </View>
  );
}

// Өз хабарламасын басып тұрғанда: көшіру, өзгерту. Көрінісі «+» мәзірімен бірдей.
const OWN_ROW = 46;
export const OWN_MENU_H = 2 * OWN_ROW + 14;
export function OwnMenu({ canEdit, onCopy, onEdit, onClose }: { canEdit: boolean; onCopy: () => void; onEdit: () => void; onClose: () => void }) {
  const { c } = useTheme();
  const hue = useHue();
  const [done, setDone] = React.useState(false); // көшірілгені мәзірдің өзінен көрінеді, сосын жабылады
  const close = React.useRef(onClose);
  close.current = onClose;
  React.useEffect(() => {
    if (!done) return;
    const timer = setTimeout(() => close.current(), 700);
    return () => clearTimeout(timer);
  }, [done]);
  const row = (icon: IconName, label: string, on: () => void) => (
    <Pressable onPress={on} accessibilityRole="menuitem"
      style={({ pressed }) => ({ height: OWN_ROW, borderRadius: 10, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
      <View style={{ width: 20, alignItems: 'center' }}><Icon name={icon} color={hue(icon, c.textPrimary)} size={19} /></View>
      <Text style={{ ...type.chat, color: c.textPrimary }}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={{ minWidth: 176, padding: 6, borderRadius: 16, backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault,
      boxShadow: SHADOW.menu }}>
      {row(done ? 'ok' : 'copy', t(done ? 'menu.copied' : 'menu.copy'), () => { if (!done) { onCopy(); setDone(true); } })}
      {canEdit ? row('pencil', t('own.edit'), () => { onClose(); onEdit(); }) : null}
    </View>
  );
}

// Хабарлама өзгертіліп жатқанда жазу жолағының үстінде тұрады.
export function EditStrip({ more, onCancel }: { more: boolean; onCancel: () => void }) {
  const { c } = useTheme();
  const hue = useHue();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, paddingLeft: 14, paddingRight: 4, paddingVertical: 6, borderRadius: 16, backgroundColor: c.bgSurface }}>
      <Icon name="pencil" color={hue('pencil', c.textSecondary)} size={17} />
      <View style={{ flex: 1 }}>
        <Text style={{ ...type.labelStrong, color: c.textPrimary }}>{t('own.title')}</Text>
        <Text style={{ ...type.label, color: c.textSecondary }}>{t(more ? 'own.noteMore' : 'own.note')}</Text>
      </View>
      <Pressable onPress={onCancel} hitSlop={6} accessibilityRole="button" accessibilityLabel={t('hist.cancel')}
        style={({ pressed }) => ({ width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
        <Icon name="close" color={c.textSecondary} size={15} />
      </Pressable>
    </View>
  );
}

export type PlusAction = 'cam' | 'gal' | 'file' | 'loc';
// «+» мәзірі: ықшам, сол жақта, жазу жолағының дәл үстінде.
export function PlusMenu({ onPick }: { onPick: (a: PlusAction) => void }) {
  const { c } = useTheme();
  const hue = useHue();
  const rows: { a: PlusAction; icon: IconName; k: Key }[] = [
    { a: 'cam', icon: 'cam24', k: 'plus.cam' },
    { a: 'gal', icon: 'gal24', k: 'plus.gal' },
    { a: 'file', icon: 'file24', k: 'plus.file' },
    { a: 'loc', icon: 'pin', k: 'plus.loc' },
  ];
  return (
    <View style={{ minWidth: 200, padding: 6, borderRadius: 16, backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault,
      boxShadow: SHADOW.menu }}>
      {rows.map((r) => (
        <Pressable key={r.a} onPress={() => onPick(r.a)} accessibilityRole="menuitem"
          style={({ pressed }) => ({ height: 46, borderRadius: 10, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
          <Icon name={r.icon} color={hue(r.icon, c.textPrimary)} size={20} />
          <Text style={{ ...type.chat, color: c.textPrimary }}>{t(r.k)}</Text>
        </Pressable>
      ))}
    </View>
  );
}

// Тіркелген фото эскизі (×  түймесімен).
export function PhotoStrip({ uris, onRemove, onOpen }: { uris: string[]; onRemove: (i: number) => void; onOpen: (uri: string) => void }) {
  const { c } = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: 8, paddingTop: 8 }}>
      {uris.map((u, i) => (
        <View key={u + i} style={{ width: 56, height: 56 }}>
          <Pressable onPress={() => onOpen(u)} accessibilityRole="imagebutton" accessibilityLabel={t('photo.open')}>
            <Image source={{ uri: u }} style={{ width: 56, height: 56, borderRadius: 12, backgroundColor: c.bgSurface2 }} />
          </Pressable>
          <Pressable onPress={() => onRemove(i)} accessibilityLabel="remove" hitSlop={8}
            style={{ position: 'absolute', right: -6, top: -6, width: 20, height: 20, borderRadius: 10, backgroundColor: c.bgBase, borderWidth: 1, borderColor: c.borderDefault, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="close" color={c.textPrimary} size={11} />
          </Pressable>
        </View>
      ))}
    </View>
  );
}
