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
        minHeight: 48, borderRadius: 24, borderWidth: 1, borderColor: c.borderDefault, backgroundColor: c.bgSurface,
        flexDirection: 'row', alignItems: 'center', paddingLeft: 6, paddingRight: 8, gap: 4,
      }}
    >
      <Pressable onPress={onPlus} accessibilityRole="button" accessibilityLabel="plus" style={({ pressed }) => ({ width: 36, height: 36, borderRadius: 999, backgroundColor: pressed ? c.bgSurface2 : 'transparent', alignItems: 'center', justifyContent: 'center' })}>
        <Icon name="plus" color={c.iconPlus} size={22} />
      </Pressable>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={c.textTertiary}
        returnKeyType="send"
        blurOnSubmit={false}
        onSubmitEditing={() => { if (!busy) onSend(); }}
        style={{ flex: 1, minWidth: 0, ...type.chat, lineHeight: 20, color: c.textPrimary, padding: 0, outlineStyle: 'none' as never }}
      />
      {(!hasText || listening) && !busy ? (
        <Pressable onPress={onMic} hitSlop={8} accessibilityRole="button" accessibilityLabel="mic"
          style={{ width: 34, height: 34, borderRadius: 999, alignItems: 'center', justifyContent: 'center', backgroundColor: listening ? c.feedbackNegative : 'transparent' }}>
          <Icon name="mic" color={listening ? '#ffffff' : c.iconMic} size={22} />
        </Pressable>
      ) : null}
      <Pressable
        onPress={busy ? onStop : onSend}
        accessibilityRole="button" accessibilityLabel="send"
        style={({ pressed }) => ({ width: 34, height: 34, borderRadius: 999, backgroundColor: active ? c.brandPrimary : c.bgSurface2, alignItems: 'center', justifyContent: 'center', transform: [{ scale: pressed ? 0.88 : 1 }] })}
      >
        <Icon name={busy ? 'stop' : 'arrowup'} color={active ? c.textOnBrand : c.iconSend} />
      </Pressable>
    </View>
  );
}
