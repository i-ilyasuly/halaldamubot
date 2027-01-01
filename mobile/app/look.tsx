import React, { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useReducedMotion } from 'react-native-reanimated';
import { TrySize } from '../src/chat/textSize';
import { t } from '../src/i18n';
import { Sample } from '../src/look/Sample';
import { SizeSlider } from '../src/look/SizeSlider';
import { ThemeSwitch } from '../src/look/ThemeSwitch';
import { Prefs, prefsStore, usePrefs } from '../src/prefs';
import { ProfileTopBar, Toggle } from '../src/profile/ProfileParts';
import { haptic } from '../src/theme/haptics';
import { type } from '../src/theme/type';
import { useTheme } from '../src/theme/useTheme';

/** Көрініс: жоғарыда жай көрініс үлгісі, астында түсі, чаттағы мәтіннің өлшемі мен қар. */
export default function Look() {
  const { c } = useTheme();
  const prefs = usePrefs();
  const still = useReducedMotion();
  const [size, setSize] = useState<number | null>(null); // сүйреп жатқандағы өлшем, әлі сақталмаған
  const snow = prefs.snow ?? !still;

  // Толық экранды жабатын ақ/қара дөңгелек толқын алынды: тема ауысқанда басқа экрандар қайта салынып,
  // анимация тоқтап қалып, экран аппақ не қап-қара болып қатып қалатын. Енді бірден, іркіліссіз ауысады.
  const pick = (theme: Prefs['theme']) => {
    if (theme === prefs.theme) return;
    haptic.soft();
    prefsStore.set({ theme });
  };

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('prof.theme')} />
      <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 12, paddingBottom: 40, gap: 20 }}>
        <TrySize.Provider value={size}><Sample snow={snow} /></TrySize.Provider>
        <View style={{ gap: 8 }}>
          <ThemeSwitch value={prefs.theme} onPick={pick} />
          <Text style={{ ...type.label, color: c.textSecondary, textAlign: 'center' }}>{t(`look.${prefs.theme}` as const)}</Text>
        </View>
        <SizeSlider value={size ?? prefs.textSize} onTry={setSize} onDone={(textSize) => { haptic.tick(); prefsStore.set({ textSize }); setSize(null); }} />
        <Pressable onPress={() => { haptic.tick(); prefsStore.set({ snow: !snow }); }} accessibilityRole="switch" accessibilityState={{ checked: snow }}
          style={{ minHeight: 44, flexDirection: 'row', alignItems: 'center' }}>
          <Text style={{ flex: 1, ...type.body, color: c.textPrimary }}>{t('look.snow')}</Text>
          <Toggle on={snow} />
        </Pressable>
      </ScrollView>
    </View>
  );
}
