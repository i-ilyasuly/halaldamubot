import React from 'react';
import { Modal, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { font } from '../theme/fonts';
import { useHue } from '../theme/hue';
import { Icon } from './Icon';
import { t } from '../i18n';

function Sheet({ visible, title, onClose, children }: { visible: boolean; title: string; onClose: () => void; children: React.ReactNode }) {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="fade" statusBarTranslucent onRequestClose={onClose}>
      <Pressable onPress={onClose} style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.45)' }}>
        <Pressable onPress={() => {}} style={{ maxHeight: '75%', backgroundColor: c.bgSurface, borderTopLeftRadius: 24, borderTopRightRadius: 24, paddingHorizontal: 12, paddingTop: 16, paddingBottom: insets.bottom + 16, gap: 8 }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 18, color: c.textPrimary, paddingHorizontal: 10 }}>{title}</Text>
          {children}
        </Pressable>
      </Pressable>
    </Modal>
  );
}

export function OptionSheet({ visible, title, options, value, onPick, onClose }: {
  visible: boolean; title: string; options: { value: string; label: string; note?: string }[]; value?: string; onPick: (v: string) => void; onClose: () => void;
}) {
  const { c } = useTheme();
  const hue = useHue();
  return (
    <Sheet visible={visible} title={title} onClose={onClose}>
      <ScrollView>
        {options.map((o) => (
          <Pressable key={o.value} onPress={() => { onClose(); onPick(o.value); }} accessibilityRole="radio" accessibilityState={{ selected: o.value === value }}
            style={({ pressed }) => ({ minHeight: 50, paddingVertical: 6, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 10, borderRadius: 12, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
            <View style={{ flex: 1 }}>
              <Text style={{ ...type.menu, color: c.textPrimary }}>{o.label}</Text>
              {o.note ? <Text style={{ ...type.label, color: c.textSecondary }}>{o.note}</Text> : null}
            </View>
            {o.value === value ? <Icon name="ok" color={hue('ok', c.textPrimary)} /> : null}
          </Pressable>
        ))}
      </ScrollView>
    </Sheet>
  );
}

export function InputSheet({ visible, title, initial, onSave, onClose }: { visible: boolean; title: string; initial: string; onSave: (v: string) => void; onClose: () => void }) {
  const { c } = useTheme();
  const [v, setV] = React.useState(initial);
  React.useEffect(() => { if (visible) setV(initial); }, [visible]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Sheet visible={visible} title={title} onClose={onClose}>
      <View style={{ paddingHorizontal: 10, gap: 12 }}>
        <TextInput autoFocus selectionColor={c.select} cursorColor={c.halalFg} selectionHandleColor={c.halalFg} value={v} onChangeText={setV} maxLength={40}
          style={{ ...type.menu, color: c.textPrimary, borderWidth: 1, borderColor: c.borderDefault, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10 }} />
        <Pressable onPress={() => { onClose(); onSave(v.trim()); }} accessibilityRole="button"
          style={{ height: 46, borderRadius: 23, alignItems: 'center', justifyContent: 'center', backgroundColor: c.tonalBg }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 16, color: c.tonalFg }}>{t('hist.ok')}</Text>
        </Pressable>
      </View>
    </Sheet>
  );
}
