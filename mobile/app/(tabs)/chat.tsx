import React, { useState } from 'react';
import { View } from 'react-native';
import { useTopInset } from '../../src/theme/useTopInset';
import { useTheme } from '../../src/theme/useTheme';
import { REF } from '../../src/theme/tokens';
import { MenuButton } from '../../src/components/MenuButton';
import { ChatEmpty } from '../../src/components/ChatEmpty';
import { InputBar } from '../../src/components/InputBar';
import { t } from '../../src/i18n';

// Эталон (Figma, 393×852): мәзір батырмасы y=56, hero y=170, жазу блогы y=692 (төменнен 30px тақ-бардан жоғары).
export default function ChatScreen() {
  const { c } = useTheme();
  const top = useTopInset();
  const [text, setText] = useState('');

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <View style={{ position: 'absolute', left: 20, top: top + (56 - REF.insetTop) }}>
        <MenuButton />
      </View>
      <View style={{ position: 'absolute', left: 0, right: 0, top: top + (170 - REF.insetTop), alignItems: 'center' }}>
        <ChatEmpty onPick={setText} />
      </View>
      <View style={{ position: 'absolute', left: 16, right: 16, bottom: 30 }}>
        <InputBar value={text} onChangeText={setText} placeholder={t('chat.placeholder')} onSend={() => setText('')} />
      </View>
    </View>
  );
}
