import React, { useState } from 'react';
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { t } from '../i18n';
import { Icon } from '../components/Icon';
import { dimmed } from '../theme/motion';
import { SHADOW } from '../theme/shadow';
import { ChatList, chatText } from './ChatList';
import { chatStore, sortChats, useChats } from './store';

// Чат табын қайта басқанда ашылатын тарих беті: артқа, іздеу, соңғы чаттар, «+».
export function HistoryView({ top }: { top: number }) {
  const { c } = useTheme();
  const { chats, currentId } = useChats();
  const [q, setQ] = useState('');
  const needle = q.trim().toLowerCase();
  const list = sortChats(chats).filter((ch) => !needle || ch.title.toLowerCase().includes(needle) || chatText(ch).toLowerCase().includes(needle));
  return (
    <View style={{ flex: 1 }}>
      <View style={{ paddingTop: top + 8, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Pressable onPress={() => chatStore.setView('chat')} accessibilityRole="button" accessibilityLabel={t('prof.back')}
          style={{ width: 36, height: 36, borderRadius: 18, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="chevL20" color={c.textPrimary} size={18} />
        </Pressable>
        <View style={{ flex: 1, height: 36, borderRadius: 18, backgroundColor: c.bgSurface, flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12 }}>
          <Icon name="search18" color={c.textTertiary} size={15} />
          <TextInput selectionColor={c.select} cursorColor={c.halalFg} selectionHandleColor={c.halalFg} value={q} onChangeText={setQ} placeholder={t('hist.search')} placeholderTextColor={c.textTertiary}
            style={{ flex: 1, padding: 0, ...type.body, color: c.textPrimary }} />
        </View>
      </View>
      <Text style={{ ...type.title, color: c.textPrimary, paddingHorizontal: 18, paddingTop: 16, paddingBottom: 8 }}>{t('hist.title')}</Text>
      <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 8, paddingBottom: 72 }} keyboardShouldPersistTaps="handled">
        {list.length ? <ChatList chats={list} onOpen={(id) => chatStore.open(id)} showDate active={currentId} />
          : <Text style={{ ...type.body, color: c.textSecondary, textAlign: 'center', paddingTop: 40 }}>{t(needle ? 'hist.results' : 'hist.empty')}</Text>}
      </ScrollView>
      <Pressable onPress={() => chatStore.newChat()} accessibilityRole="button" accessibilityLabel={t('hist.new')}
        style={({ pressed }) => ({ position: 'absolute', right: 16, bottom: 12, width: 44, height: 44, borderRadius: 22, backgroundColor: c.tonalBg, alignItems: 'center', justifyContent: 'center', boxShadow: SHADOW.lift, opacity: dimmed(pressed) })}>
        <Icon name="plus" color={c.tonalFg} />
      </Pressable>
    </View>
  );
}
