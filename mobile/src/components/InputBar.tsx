import React from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { Icon } from './Icon';
import { type } from '../theme/type';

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
  listening?: boolean;
};

// Figma «Input bar / Pill»: 361×48, pad 6, gap 8, 1px border/default, fill bg/surface.
export function InputBar({ value, onChangeText, placeholder, busy, onSend, onStop, onPlus, onMic, hasAttachment, listening }: Props) {
  const { c } = useTheme();
  const hasText = value.trim().length > 0 || !!hasAttachment;
  const active = busy || hasText;
  return (
    <View
      style={{
        minHeight: 44, borderRadius: 22, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface,
        flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6, gap: 8,
      }}
    >
      <Pressable onPress={onPlus} accessibilityRole="button" accessibilityLabel="plus" style={{ width: 32, height: 32, borderRadius: 999, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}>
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
        style={{ flex: 1, minWidth: 0, ...type.body, color: c.textPrimary, padding: 0, outlineStyle: 'none' as never }}
      />
      {(!hasText || listening) && !busy ? (
        <Pressable onPress={onMic} hitSlop={8} accessibilityRole="button" accessibilityLabel="mic"
          style={{ width: 30, height: 30, borderRadius: 999, alignItems: 'center', justifyContent: 'center', backgroundColor: listening ? c.feedbackNegative : 'transparent' }}>
          <Icon name="mic" color={listening ? '#ffffff' : c.iconMic} size={18} />
        </Pressable>
      ) : null}
      <Pressable
        onPress={busy ? onStop : onSend}
        accessibilityRole="button" accessibilityLabel="send"
        style={({ pressed }) => ({ width: 32, height: 32, borderRadius: 999, backgroundColor: active ? c.brandPrimary : c.bgSurface2, alignItems: 'center', justifyContent: 'center', transform: [{ scale: pressed ? 0.88 : 1 }] })}
      >
        <Icon name={busy ? 'stop' : 'arrowup'} color={active ? '#ffffff' : c.iconSend} />
      </Pressable>
    </View>
  );
}
