import React from 'react';
import { View } from 'react-native';
import { Tabs, TabList, TabSlot, TabTrigger } from 'expo-router/ui';
import { useTheme } from '../../src/theme/useTheme';
import { TabBarContainer, TabButton } from '../../src/components/TabBar';
import { t } from '../../src/i18n';
import { chatStore } from '../../src/chat/store';

export default function TabsLayout() {
  const { c } = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <Tabs>
        <TabSlot />
        <TabList asChild>
          <TabBarContainer>
            <TabTrigger name="chat" href="/chat" asChild><TabButton icon="tabChat" label={t('tab.chat')} onReselect={() => chatStore.toggleView()} /></TabTrigger>
            <TabTrigger name="scanner" href="/scanner" asChild><TabButton icon="tabScan" label={t('tab.scanner')} /></TabTrigger>
            <TabTrigger name="places" href="/places" asChild><TabButton icon="tabPlaces" label={t('tab.places')} /></TabTrigger>
          </TabBarContainer>
        </TabList>
      </Tabs>
    </View>
  );
}
