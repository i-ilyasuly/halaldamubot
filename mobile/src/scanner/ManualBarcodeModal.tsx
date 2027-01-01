import React, { useState } from 'react';
import { KeyboardAvoidingView, Modal, Platform, Pressable, Text, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t } from '../i18n';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';

/** Штрих-код жыртылған не оқылмай қалған кезде 8–14 цифрды қолмен енгізу. */
export function ManualBarcodeModal({ open, onClose, onSubmit }: { open: boolean; onClose: () => void; onSubmit: (code: string) => void }) {
  const { c } = useTheme();
  const [val, setVal] = useState('');
  const [err, setErr] = useState(false);

  const digits = val.replace(/\D+/g, '');
  const submit = () => {
    if (digits.length < 8 || digits.length > 14) { setErr(true); return; }
    setErr(false);
    setVal('');
    onSubmit(digits);
    onClose();
  };
  const close = () => { setErr(false); onClose(); };

  return (
    <Modal visible={open} transparent animationType="fade" onRequestClose={close}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <Pressable onPress={close} style={{ flex: 1, backgroundColor: c.scrimStrong, justifyContent: 'center', padding: 20 }}>
          <Pressable onPress={() => {}} style={{ borderRadius: 20, padding: 18, gap: 12, backgroundColor: c.bgBase }}>
            <Text style={{ ...type.title, color: c.textPrimary }}>{t('scan.manualTitle')}</Text>
            <TextInput
              value={val}
              onChangeText={(s) => { setVal(s.replace(/[^\d\s-]/g, '').slice(0, 18)); if (err) setErr(false); }}
              placeholder={t('scan.manualPlaceholder')}
              placeholderTextColor={c.textTertiary}
              keyboardType="number-pad"
              returnKeyType="search"
              autoFocus
              onSubmitEditing={submit}
              style={{ height: 46, borderRadius: 12, paddingHorizontal: 14, backgroundColor: c.bgSurface, color: c.textPrimary, ...type.bodyStrong, borderWidth: 1, borderColor: err ? c.haramSolid : c.borderDefault }}
            />
            {err ? <Text style={{ ...type.micro, color: c.haramSolid }}>{t('scan.manualBad')}</Text> : null}
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <View style={{ flex: 1 }}><OutlineButton label={t('hist.cancel')} onPress={close} /></View>
              <View style={{ flex: 1 }}><PrimaryButton label={t('scan.manualGo')} onPress={submit} /></View>
            </View>
          </Pressable>
        </Pressable>
      </KeyboardAvoidingView>
    </Modal>
  );
}
