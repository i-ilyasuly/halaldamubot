import React from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { BUBBLE, BubbleText } from '../src/components/ChatThread';
import { Glyph } from '../src/components/Glyph';
import { Icon, IconName } from '../src/components/Icon';
import { Status } from '../src/components/Status';
import { t } from '../src/i18n';
import { tap } from '../src/places/haptics';
import { prefsStore } from '../src/prefs';
import { ProfileTopBar } from '../src/profile/ProfileParts';
import { font } from '../src/theme/fonts';
import { dimmed } from '../src/theme/motion';
import { AccentId, VISIBLE_ACCENTS } from '../src/theme/palette';
import { SHADOW } from '../src/theme/shadow';
import { type } from '../src/theme/type';
import { useTheme } from '../src/theme/useTheme';

const HEAD = 48;
const BAR = 42;
const SWATCH = 50;

function Knob({ icon, color, size = 18 }: { icon: IconName; color: string; size?: number }) {
  const { c } = useTheme();
  return (
    <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: c.bgSurface, alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={icon} color={color} size={size} />
    </View>
  );
}

/** Чат беті түріндегі тірі үлгі: осы акцентте не өзгеретінін және ненің сол күйі қалатынын қысқаша көрсетеді. */
function AccentPreview() {
  const { c, scheme } = useTheme();
  return (
    <View
      pointerEvents="none"
      accessible
      accessibilityRole="summary"
      accessibilityLabel={t('accent.q')}
      style={{
        borderRadius: 28,
        borderWidth: 1,
        borderColor: c.borderDefault,
        backgroundColor: c.bgBase,
        overflow: 'hidden',
      }}
    >
      {/* Шағын чат тақырыбы */}
      <View style={{ height: HEAD, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Knob icon="menu" color={c.iconMenu} />
        <View style={{ flex: 1 }} />
        <View style={{ paddingHorizontal: 11, height: 28, borderRadius: 14, backgroundColor: c.brandSoft, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ ...type.labelStrong, color: c.brandSoftFg }}>Halal ma?</Text>
        </View>
        <View style={{ flex: 1 }} />
        <Knob icon="newchat" color={c.tabIconActive} />
      </View>

      {/* Сұрақ көпіршігі мен түсіндірме жауап */}
      <View style={{ paddingHorizontal: 14, paddingBottom: 14, gap: 11 }}>
        <View style={{ alignSelf: 'flex-end', maxWidth: '86%', borderRadius: BUBBLE.radius, backgroundColor: c.bubbleUser }}>
          <BubbleText text={t('accent.q')} />
        </View>

        <View style={{ gap: 8 }}>
          <Text style={{ ...type.body, color: c.textPrimary }}>
            {t('accent.a1Before')}
            <Text style={{ fontFamily: font.semibold, color: c.brandLink }}>{t('accent.a1Link')}</Text>
            {t('accent.a1After')}
          </Text>

          {/* Акцентпен өзгеретін негізгі элементтер үлгісі */}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
            <View style={{ height: 32, paddingHorizontal: 13, borderRadius: 999, backgroundColor: c.routeSolid, flexDirection: 'row', alignItems: 'center', gap: 5 }}>
              <Glyph name="routing-2" color={c.routeSolidFg} size={15} />
              <Text style={{ ...type.footnoteStrong, color: c.routeSolidFg }}>{t('accent.btnPrimary')}</Text>
            </View>
            <View style={{ height: 32, paddingHorizontal: 13, borderRadius: 999, backgroundColor: c.brandSoft, alignItems: 'center', justifyContent: 'center' }}>
              <Text style={{ ...type.footnoteStrong, color: c.brandSoftFg }}>{t('accent.btnSoft')}</Text>
            </View>
            <View style={{ width: 44, height: 32, borderRadius: 16, backgroundColor: c.tabActiveBg, alignItems: 'center', justifyContent: 'center' }}>
              <Glyph name="messages-2" color={c.tabIconActive} size={19} />
            </View>
          </View>

          <Text style={{ ...type.footnote, color: c.textSecondary, paddingTop: 2 }}>
            {t('accent.a2')}
          </Text>

          {/* Өзгермейтін ресми ҚМДБ мәртебе белгілері */}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            <Status kind="active" text={t('accent.stActive')} />
            <Status kind="expired" text={t('accent.stExpired')} />
            <Status kind="stopped" text={t('accent.stStopped')} />
          </View>
        </View>
      </View>

      {/* Шағын чат енгізу жолағы */}
      <View
        style={{
          height: BAR,
          marginHorizontal: 12,
          borderRadius: BAR / 2,
          backgroundColor: scheme === 'dark' ? c.bgSurface : c.bgBase,
          boxShadow: SHADOW.bar,
          flexDirection: 'row',
          alignItems: 'center',
          paddingHorizontal: 7,
          gap: 9,
        }}
      >
        <View style={{ width: 28, height: 28, borderRadius: 14, backgroundColor: c.bgSurface2, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="plus" color={c.iconPlus} size={16} />
        </View>
        <Text numberOfLines={1} style={{ flex: 1, ...type.body, color: c.textTertiary }}>{t('chat.placeholder')}</Text>
        <View style={{ width: 28, height: 28, borderRadius: 14, backgroundColor: c.brandSoft, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="arrowup" color={c.brandSoftFg} size={15} />
        </View>
      </View>
      <View style={{ height: 12 }} />
    </View>
  );
}

/** Қосымшаның негізгі акцент түсін таңдау беті (Профиль → Қосымша түсі). */
export default function AccentScreen() {
  const { c, scheme, accent } = useTheme();

  const pick = (next: AccentId) => {
    tap(10);
    if (next === accent) return;
    prefsStore.set({ accent: next });
  };

  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('prof.accent')} />
      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 12, paddingBottom: 40, gap: 20 }}
      >
        <AccentPreview />

        <View style={{ borderRadius: 20, backgroundColor: c.bgSurface, padding: 16, gap: 16 }}>
          <Text style={{ ...type.heading, color: c.textPrimary }}>{t('accent.pickTitle')}</Text>

          <View
            accessibilityRole="radiogroup"
            style={{ flexDirection: 'row', flexWrap: 'wrap', rowGap: 18, justifyContent: 'flex-start' }}
          >
            {VISIBLE_ACCENTS.map((item) => {
              const selected = item.id === accent;
              const fill = scheme === 'dark' ? item.swatchDark : item.swatch;
              const checkInk = scheme === 'dark' ? item.checkDark : item.check;
              const label = t(`accent.${item.id}` as const);
              const needsRingBorder = item.id === 'mono';
              return (
                <Pressable
                  key={item.id}
                  onPress={() => pick(item.id)}
                  accessibilityRole="radio"
                  accessibilityState={{ selected }}
                  accessibilityLabel={label}
                  style={({ pressed }) => ({
                    width: '33.333%',
                    alignItems: 'center',
                    gap: 7,
                    opacity: dimmed(pressed),
                  })}
                >
                  <View
                    style={{
                      width: SWATCH + 10,
                      height: SWATCH + 10,
                      borderRadius: (SWATCH + 10) / 2,
                      borderWidth: selected ? 2.5 : 1.5,
                      borderColor: selected ? c.brandPrimary : 'transparent',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <View
                      style={{
                        width: SWATCH,
                        height: SWATCH,
                        borderRadius: SWATCH / 2,
                        backgroundColor: fill,
                        borderWidth: needsRingBorder ? 1 : 0,
                        borderColor: c.borderStrong,
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      {selected ? (
                        <Glyph name="verify-bold" color={checkInk} size={22} />
                      ) : item.seasonal ? (
                        <Glyph name="moon" color={checkInk} size={20} />
                      ) : null}
                    </View>
                  </View>
                  <Text
                    numberOfLines={1}
                    style={{
                      ...(selected ? type.labelStrong : type.label),
                      color: selected ? c.textPrimary : c.textSecondary,
                      textAlign: 'center',
                    }}
                  >
                    {label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <Text style={{ ...type.label, color: c.textSecondary, textAlign: 'center' }}>
            {t(`accent.desc.${accent}` as const)}
          </Text>
        </View>
      </ScrollView>
    </View>
  );
}
