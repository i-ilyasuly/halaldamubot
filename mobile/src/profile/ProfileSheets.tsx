import React, { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Linking, Modal, Platform, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../theme/useTheme';
import { haptic } from '../theme/haptics';
import { type } from '../theme/type';
import { Key, t } from '../i18n';
import { OutlineButton, PrimaryButton } from '../places/PlacesParts';
import { RowTile } from '../components/Tile';
import { sendFeedback } from '../api/client';
import { installId } from '../chat/installId';
import { authStore } from '../auth/authStore';
import { prefsStore } from '../prefs';

const QMDB_URL = 'https://halaldamu.kz';
const BUG_REASONS: Key[] = ['bug.r1', 'bug.r2', 'bug.r3', 'bug.r4'];

function SheetFrame({ visible, onClose, children }: { visible: boolean; onClose: () => void; children: React.ReactNode }) {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="fade" statusBarTranslucent onRequestClose={onClose}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <Pressable onPress={onClose} style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: c.scrim }}>
          <Pressable
            onPress={() => {}}
            style={{
              maxHeight: '88%',
              backgroundColor: c.bgBase,
              borderTopLeftRadius: 28,
              borderTopRightRadius: 28,
              paddingTop: 10,
              paddingHorizontal: 20,
              paddingBottom: Math.max(insets.bottom, 16) + 12,
              gap: 14,
            }}
          >
            <View style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 999, backgroundColor: c.borderStrong }} />
            {children}
          </Pressable>
        </Pressable>
      </KeyboardAvoidingView>
    </Modal>
  );
}

/** Профильден қосымша қатесі туралы хабарлау беті. */
export function BugReportSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const { c } = useTheme();
  const [sel, setSel] = useState(0);
  const [comment, setComment] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (visible) {
      setSel(0);
      setComment('');
      setSending(false);
    }
  }, [visible]);

  const submit = async () => {
    if (sending) return;
    setSending(true);
    const prefs = prefsStore.get();
    const lang = prefs.lang === 'ru' ? 'ru' : 'kz';
    const reasonLabel = t(BUG_REASONS[sel]);
    const fullComment = [reasonLabel, comment.trim()].filter(Boolean).join(' — ');
    const ok = await sendFeedback(
      {
        kind: 'report',
        reason: sel,
        question: '[Profile Bug Report]',
        comment: fullComment,
        lang,
      },
      await installId(),
      await authStore.getAccessToken(),
    );
    setSending(false);
    if (ok) {
      haptic.success();
      onClose();
      Alert.alert(t('bug.sentTitle'), t('bug.sentBody'));
    } else {
      haptic.error();
      Alert.alert(t('bug.title'), t('bug.fail'));
    }
  };

  return (
    <SheetFrame visible={visible} onClose={onClose}>
      <ScrollView showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: 14 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <RowTile icon="flag" tint="orange" size={38} />
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={{ ...type.title, color: c.textPrimary }}>{t('bug.title')}</Text>
            <Text style={{ ...type.label, color: c.textSecondary }}>{t('bug.sub')}</Text>
          </View>
        </View>
        <View style={{ gap: 8 }}>
          {BUG_REASONS.map((k, i) => {
            const on = i === sel;
            return (
              <Pressable
                key={k}
                onPress={() => { haptic.tick(); setSel(i); }}
                accessibilityRole="radio"
                accessibilityState={{ selected: on }}
                style={{
                  minHeight: 46,
                  paddingVertical: 10,
                  paddingHorizontal: 14,
                  flexDirection: 'row',
                  alignItems: 'center',
                  gap: 12,
                  borderRadius: 14,
                  borderWidth: 1,
                  borderColor: on ? c.brandPrimary : c.borderDefault,
                  backgroundColor: on ? c.brandSoft : c.bgSurface,
                }}
              >
                <View
                  style={{
                    width: 20,
                    height: 20,
                    borderRadius: 999,
                    borderWidth: 2,
                    borderColor: on ? c.brandPrimary : c.borderStrong,
                    backgroundColor: c.bgBase,
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  {on ? <View style={{ width: 10, height: 10, borderRadius: 999, backgroundColor: c.brandPrimary }} /> : null}
                </View>
                <Text style={{ flex: 1, ...type.body, color: c.textPrimary }}>{t(k)}</Text>
              </Pressable>
            );
          })}
        </View>
        <View
          style={{
            minHeight: 78,
            paddingVertical: 10,
            paddingHorizontal: 14,
            borderRadius: 14,
            borderWidth: 1,
            borderColor: c.borderDefault,
            backgroundColor: c.bgSurface,
          }}
        >
          <TextInput
            value={comment}
            onChangeText={setComment}
            multiline
            maxLength={500}
            placeholder={t('bug.comment')}
            placeholderTextColor={c.textTertiary}
            selectionColor={c.select}
            cursorColor={c.brandSoftFg}
            selectionHandleColor={c.brandSoftFg}
            style={{ padding: 0, ...type.body, color: c.textPrimary, minHeight: 56, textAlignVertical: 'top', outlineStyle: 'none' as never }}
          />
        </View>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <OutlineButton label={t('rep.cancel')} onPress={onClose} flex={1} />
          <PrimaryButton label={sending ? t('orgReq.sending') : t('rep.send')} onPress={() => void submit()} flex={1} />
        </View>
      </ScrollView>
    </SheetFrame>
  );
}

function Field({
  label,
  value,
  onChangeText,
  placeholder,
  multiline,
  keyboardType,
  maxLength = 120,
}: {
  label: string;
  value: string;
  onChangeText: (v: string) => void;
  placeholder: string;
  multiline?: boolean;
  keyboardType?: 'default' | 'phone-pad';
  maxLength?: number;
}) {
  const { c } = useTheme();
  return (
    <View style={{ gap: 5 }}>
      <Text style={{ ...type.labelStrong, color: c.textSecondary }}>{label}</Text>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={c.textTertiary}
        multiline={multiline}
        keyboardType={keyboardType}
        maxLength={maxLength}
        selectionColor={c.select}
        cursorColor={c.brandSoftFg}
        selectionHandleColor={c.brandSoftFg}
        style={{
          ...type.body,
          color: c.textPrimary,
          backgroundColor: c.bgSurface,
          borderWidth: 1,
          borderColor: c.borderDefault,
          borderRadius: 14,
          paddingHorizontal: 14,
          paddingVertical: multiline ? 10 : 11,
          minHeight: multiline ? 68 : 44,
          textAlignVertical: multiline ? 'top' : 'center',
          outlineStyle: 'none' as never,
        }}
      />
    </View>
  );
}

/** Профильден өз мекемесін қосымшаға қосуға өтінім жіберу беті. */
export function AddOrgSheet({ visible, initialCity, onClose }: { visible: boolean; initialCity: string; onClose: () => void }) {
  const { c } = useTheme();
  const [orgName, setOrgName] = useState('');
  const [city, setCity] = useState('');
  const [certNum, setCertNum] = useState('');
  const [phone, setPhone] = useState('');
  const [note, setNote] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (visible) {
      setOrgName('');
      setCity(initialCity);
      setCertNum('');
      setPhone('');
      setNote('');
      setSending(false);
    }
  }, [visible, initialCity]);

  const submit = async () => {
    if (sending) return;
    const cleanName = orgName.trim();
    const cleanPhone = phone.trim();
    if (!cleanName || !cleanPhone) {
      haptic.warning();
      Alert.alert(t('orgReq.title'), t('orgReq.required'));
      return;
    }
    setSending(true);
    const prefs = prefsStore.get();
    const lang = prefs.lang === 'ru' ? 'ru' : 'kz';
    const details = [
      city.trim() ? `Қала: ${city.trim()}` : '',
      certNum.trim() ? `Сертификат: ${certNum.trim()}` : '',
      `Байланыс: ${cleanPhone}`,
      note.trim() ? `Ескертпе: ${note.trim()}` : '',
    ]
      .filter(Boolean)
      .join(' | ');
    const ok = await sendFeedback(
      {
        kind: 'org_request',
        question: cleanName,
        comment: details,
        lang,
      },
      await installId(),
      await authStore.getAccessToken(),
    );
    setSending(false);
    if (ok) {
      haptic.success();
      onClose();
      Alert.alert(t('orgReq.sentTitle'), t('orgReq.sentBody'));
    } else {
      haptic.error();
      Alert.alert(t('orgReq.title'), t('orgReq.fail'));
    }
  };

  return (
    <SheetFrame visible={visible} onClose={onClose}>
      <ScrollView showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: 12 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <RowTile icon="shop-add" tint="green" size={40} />
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={{ ...type.title, color: c.textPrimary }}>{t('orgReq.title')}</Text>
            <Text style={{ ...type.label, color: c.textSecondary }}>{t('orgReq.sub')}</Text>
          </View>
        </View>
        <Field label={t('orgReq.name')} value={orgName} onChangeText={setOrgName} placeholder={t('orgReq.namePh')} maxLength={120} />
        <Field label={t('orgReq.city')} value={city} onChangeText={setCity} placeholder={t('orgReq.cityPh')} maxLength={60} />
        <Field label={t('orgReq.cert')} value={certNum} onChangeText={setCertNum} placeholder={t('orgReq.certPh')} maxLength={60} />
        <Field label={t('orgReq.phone')} value={phone} onChangeText={setPhone} placeholder={t('orgReq.phonePh')} keyboardType="phone-pad" maxLength={40} />
        <Field label={t('orgReq.note')} value={note} onChangeText={setNote} placeholder={t('orgReq.notePh')} multiline maxLength={300} />
        <View style={{ flexDirection: 'row', gap: 8, marginTop: 2 }}>
          <OutlineButton label={t('rep.cancel')} onPress={onClose} flex={1} />
          <PrimaryButton label={sending ? t('orgReq.sending') : t('orgReq.send')} onPress={() => void submit()} flex={1.4} />
        </View>
        <Pressable
          onPress={() => { Linking.openURL(QMDB_URL).catch(() => {}); }}
          accessibilityRole="link"
          style={{ paddingTop: 4, alignItems: 'center', gap: 2 }}
        >
          <Text style={{ ...type.label, color: c.textTertiary }}>{t('orgReq.noCert')}</Text>
          <Text style={{ ...type.labelStrong, color: c.brandSoftFg }}>{t('orgReq.noCertLink')}</Text>
        </Pressable>
      </ScrollView>
    </SheetFrame>
  );
}
