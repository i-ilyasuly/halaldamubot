import React from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { font } from '../theme/fonts';
import { Icon } from './Icon';

type Props = {
  value: string;
  onChangeText: (v: string) => void;
  placeholder: string;
  busy?: boolean;          // жауап күтілуде: «Тоқтату» батырмасы
  onSend: () => void;
  onStop?: () => void;
  onPlus?: () => void;
  onMic?: () => void;
  hasAttachment?: boolean;
};

// Figma «Input bar / Pill»: 361×48, pad 6, gap 8, 1px border/default, fill bg/surface.
export function InputBar({ value, onChangeText, placeholder, busy, onSend, onStop, onPlus, onMic, hasAttachment }: Props) {
  const { c } = useTheme();
  const hasText = value.trim().length > 0 || !!hasAttachment;
  const active = busy || hasText;
  return (
    <View
      style={{
        height: 48, borderRadius: 999, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface,
        flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6, gap: 8,
      }}
    >
      <Pressable onPress={onPlus} style={{ width: 34, height: 34, borderRadius: 999, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="plus" color={c.iconPlus} />
      </Pressable>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={c.textTertiary}
        returnKeyType="send"
        blurOnSubmit={false}
        onSubmitEditing={() => { if (!busy) onSend(); }}
        style={{ flex: 1, minWidth: 0, fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: c.textPrimary, padding: 0, outlineStyle: 'none' as never }}
      />
      {!hasText && !busy ? (
        <Pressable onPress={onMic} style={{ width: 20, height: 20 }}>
          <Icon name="mic" color={c.iconMic} />
        </Pressable>
      ) : null}
      <Pressable
        onPress={busy ? onStop : onSend}
        style={{ width: 36, height: 36, borderRadius: 999, backgroundColor: active ? c.brandPrimary : c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}
      >
        <Icon name={busy ? 'stop' : 'arrowup'} color={active ? '#ffffff' : c.iconSend} />
      </Pressable>
    </View>
  );
}
