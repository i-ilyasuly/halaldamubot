import React, { useRef, useState } from 'react';
import { Platform, ScrollView, View } from 'react-native';
import { useTheme } from '../../src/theme/useTheme';
import { useTopInset } from '../../src/theme/useTopInset';
import { useKeyboardVisible } from '../../src/theme/useKeyboard';
import { REF } from '../../src/theme/tokens';
import { MenuButton } from '../../src/components/MenuButton';
import { ChatEmpty } from '../../src/components/ChatEmpty';
import { InputBar } from '../../src/components/InputBar';
import { Chip } from '../../src/components/Chip';
import { ChatThread, Message } from '../../src/components/ChatThread';
import { answerText } from '../../src/components/AnswerText';
import { api, ApiItem } from '../../src/api/client';
import { t } from '../../src/i18n';

// Вебте (тек салыстыру үшін): ?chatTop=330 тізімнің жоғарғы бастамасын Figma-дағы нақты кадрмен теңестіреді.
function chatTopOverride(): number | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const v = new URLSearchParams(window.location.search).get('chatTop');
  return v === null ? null : Number(v);
}
function demoParams(): { msgs: Message[]; loading: boolean; text: string } | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return null;
  const q = new URLSearchParams(window.location.search);
  const demo = q.get('demo');
  if (demo === 'typing') return { msgs: [{ id: 'a', role: 'user', text: 'Рахат шоколады халал ма?' }, { id: 'b', role: 'assistant', text: 'Иә, «Рахат шоколады» ҚМДБ базасында тіркелген. Сертификат 31.12.2027 дейін жарамды.' }], loading: false, text: 'Алтын Дән ұны' };
  if (demo === 'loading') return { msgs: [{ id: 'a', role: 'user', text: 'Алтын Дән ұны халал ма?' }], loading: true, text: '' };
  return null;
}

// Эталон (Figma, 393×852): мәзір y=56, hero y=170, чат тізімі y=120, жазу блогы төменнен 30px (пернетақтамен — 12px).
export default function ChatScreen() {
  const { c } = useTheme();
  const top = useTopInset();
  const kb = useKeyboardVisible();
  const demo = useRef(demoParams()).current;
  const [text, setText] = useState(demo?.text ?? '');
  const [messages, setMessages] = useState<Message[]>(demo?.msgs ?? []);
  const [loading, setLoading] = useState(demo?.loading ?? false);
  const [suggestions, setSuggestions] = useState<string[]>(demo?.text ? ['Алтын Дән ұны', 'Алтын Дән макарон'] : []);
  const aborted = useRef(false);
  const seq = useRef(0);

  const onChange = (v: string) => {
    setText(v);
    const q = v.trim();
    if (q.length < 3) { setSuggestions([]); return; }
    const my = ++seq.current;
    api.search(q).then((r) => {
      if (my !== seq.current) return;
      const seen = new Set<string>();
      setSuggestions(r.items.map((i) => i.title).filter((x) => x && !seen.has(x) && seen.add(x)).slice(0, 2));
    }).catch(() => setSuggestions([]));
  };

  const send = async (raw?: string) => {
    const q = (raw ?? text).trim();
    if (!q || loading) return;
    aborted.current = false;
    setMessages((m) => [...m, { id: `u${Date.now()}`, role: 'user', text: q }]);
    setText(''); setSuggestions([]); setLoading(true);
    let reply: string;
    try {
      const r = await api.search(q);
      reply = r.items.length ? answerText(r.items) : t('chat.notFound');
    } catch { reply = t('chat.error'); }
    if (aborted.current) return;
    setMessages((m) => [...m, { id: `a${Date.now()}`, role: 'assistant', text: reply }]);
    setLoading(false);
  };
  const stop = () => { aborted.current = true; setLoading(false); };

  const empty = messages.length === 0 && !loading;
  const showSuggestions = kb && suggestions.length > 0 && !loading;
  const chatTop = chatTopOverride() ?? 120;

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ position: 'absolute', left: 20, top: top + (56 - REF.insetTop) }}>
        <MenuButton />
      </View>
      {empty ? (
        <View style={{ position: 'absolute', left: 0, right: 0, top: top + (170 - REF.insetTop), alignItems: 'center' }}>
          <ChatEmpty onPick={(s) => { setText(s); }} />
        </View>
      ) : (
        <ScrollView
          style={{ position: 'absolute', left: 0, right: 0, top: top + (chatTop - REF.insetTop), bottom: 80 }}
          contentContainerStyle={{ paddingHorizontal: 16 }}
          keyboardShouldPersistTaps="handled"
        >
          <ChatThread messages={messages} loading={loading} />
        </ScrollView>
      )}
      <View style={{ position: 'absolute', left: 16, right: 16, bottom: kb ? 12 : 30, gap: 8 }}>
        {showSuggestions ? (
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {suggestions.map((s) => <Chip key={s} label={s} onPress={() => send(s)} />)}
          </View>
        ) : null}
        <InputBar value={text} onChangeText={onChange} placeholder={t('chat.placeholder')} busy={loading} onSend={() => send()} onStop={stop} />
      </View>
    </View>
  );
}
