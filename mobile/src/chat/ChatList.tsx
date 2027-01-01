import React, { useState } from 'react';
import { Modal, Pressable, Share, Text, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t } from '../i18n';
import { useHue } from '../theme/hue';
import { Icon, IconName } from '../components/Icon';
import { FadeIn } from '../components/FadeIn';
import { chatStore } from './store';
import { TopicIcon } from './topics';
import { guessTopic } from './topicGuess';
import type { Chat } from './types';

const stripHtml = (s: string) => s.replace(/<br\s*\/?>|<\/(p|li|h\d|tr|blockquote)>/gi, '\n').replace(/<[^>]+>/g, '').replace(/&nbsp;/gi, ' ').replace(/&amp;/g, '&').trim();

export function chatText(c: Chat) {
  return c.messages.map((m) => (
    m.card ? `${m.card.title} — ${m.card.bannerTitle}`
      : m.text || (m.html ? stripHtml(m.html) : '') || (m.products?.length ? m.products.map((p) => p.name).join(', ') : '')
  )).filter(Boolean).join('\n\n');
}

// Сервер нақты белгі берсе, сол; бермесе не жалпы белгі берсе, сұрақтың өзінен табылады.
const topicOf = (ch: Chat) => (ch.icon && ch.icon !== 'message-circle' ? ch.icon : guessTopic(`${ch.title} ${ch.messages.find((m) => m.role === 'user')?.text ?? ''}`) ?? ch.icon);

export function dayLabel(ts: number, now = new Date()): string {
  const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diff = Math.round((start(now) - start(new Date(ts))) / 86400000);
  if (diff <= 0) return t('hist.today');
  if (diff === 1) return t('hist.yesterday');
  const d = new Date(ts);
  return `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}`;
}

// Чаттар тізімі: басу — ашу, ұзақ басу — атын өзгерту / бекіту / бөлісу / жою (Figma «2 · Мәзір · чатты ұзақ басу»).
export function ChatList({ chats, onOpen, showDate, active }: { chats: Chat[]; onOpen: (id: string) => void; showDate?: boolean; active?: string | null }) {
  const { c } = useTheme();
  const hue = useHue();
  const [menu, setMenu] = useState<Chat | null>(null);
  const [rename, setRename] = useState<{ id: string; title: string } | null>(null);
  const items: { icon: IconName; label: string; danger?: boolean; on: (ch: Chat) => void }[] = [
    { icon: 'pencil', label: t('hist.rename'), on: (ch) => setRename({ id: ch.id, title: ch.title }) },
    { icon: 'pinned', label: menu?.pinned ? t('hist.unpin') : t('hist.pin'), on: (ch) => chatStore.togglePin(ch.id) },
    { icon: 'share', label: t('menu.share'), on: (ch) => { Share.share({ message: chatText(ch) || ch.title }).catch(() => {}); } },
    { icon: 'trash', label: t('hist.delete'), danger: true, on: (ch) => chatStore.remove(ch.id) },
  ];
  return (
    <View>
      {chats.map((ch) => (
        <Pressable key={ch.id} onPress={() => onOpen(ch.id)} onLongPress={() => setMenu(ch)} delayLongPress={350} accessibilityRole="button"
          style={({ pressed }) => ({ minHeight: 50, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: pressed || active === ch.id ? c.bgSurface2 : 'transparent' })}>
          <TopicIcon name={topicOf(ch)} />
          <Text numberOfLines={1} style={{ flex: 1, ...type.menu, color: c.textPrimary }}>{ch.title}</Text>
          {ch.pinned ? <Icon name="pinned" color={hue('pinned', c.textTertiary)} size={13} /> : null}
          {showDate ? <Text style={{ ...type.micro, color: c.textTertiary }}>{dayLabel(ch.updatedAt)}</Text> : null}
        </Pressable>
      ))}

      <Modal visible={!!menu} transparent animationType="fade" onRequestClose={() => setMenu(null)}>
        <Pressable onPress={() => setMenu(null)} style={{ flex: 1, backgroundColor: c.scrim, alignItems: 'center', justifyContent: 'center' }}>
          <FadeIn style={{ width: 270, borderRadius: 18, padding: 6, backgroundColor: c.bgSurface, borderWidth: 1, borderColor: c.borderDefault }}>
            <Text numberOfLines={1} style={{ ...type.labelStrong, color: c.textTertiary, paddingHorizontal: 10, paddingVertical: 8 }}>{menu?.title}</Text>
            {items.map((i) => (
              <Pressable key={i.icon} onPress={() => { const ch = menu!; setMenu(null); i.on(ch); }} accessibilityRole="menuitem"
                style={({ pressed }) => ({ height: 50, flexDirection: 'row', alignItems: 'center', gap: 14, paddingHorizontal: 10, borderRadius: 10, backgroundColor: pressed ? c.bgSurface2 : 'transparent' })}>
                <Icon name={i.icon} color={hue(i.icon, c.textPrimary)} size={20} />
                <Text style={{ ...type.menu, color: i.danger ? c.feedbackNegative : c.textPrimary }}>{i.label}</Text>
              </Pressable>
            ))}
          </FadeIn>
        </Pressable>
      </Modal>

      <Modal visible={!!rename} transparent animationType="fade" onRequestClose={() => setRename(null)}>
        <View style={{ flex: 1, backgroundColor: c.scrim, justifyContent: 'center', padding: 24 }}>
          <View style={{ borderRadius: 16, padding: 16, gap: 12, backgroundColor: c.bgSurface }}>
            <Text style={{ ...type.heading, color: c.textPrimary }}>{t('hist.rename')}</Text>
            <TextInput autoFocus selectionColor={c.select} cursorColor={c.brandSoftFg} selectionHandleColor={c.brandSoftFg} value={rename?.title ?? ''} onChangeText={(v) => setRename((r) => r && { ...r, title: v })} maxLength={60}
              style={{ ...type.body, color: c.textPrimary, borderWidth: 1, borderColor: c.borderDefault, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8 }} />
            <View style={{ flexDirection: 'row', justifyContent: 'flex-end', gap: 20 }}>
              <Text onPress={() => setRename(null)} style={{ ...type.bodyStrong, color: c.textSecondary }}>{t('hist.cancel')}</Text>
              <Text onPress={() => { chatStore.rename(rename!.id, rename!.title); setRename(null); }} style={{ ...type.bodyStrong, color: c.brandPrimary }}>{t('hist.ok')}</Text>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}
