import React, { useEffect } from 'react';
import {
  BackHandler,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import Animated from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';
import { AppLoader } from '../components/AppLoader';
import { Glyph } from '../components/Glyph';
import { t } from '../i18n';
import { usePrefs } from '../prefs';
import { GlyphName } from '../theme/glyphs';
import { dimmed, show } from '../theme/motion';
import { TILE_ALPHA, Tint, TINTS } from '../theme/tiles';
import { radius } from '../theme/tokens';
import { type } from '../theme/type';
import { useTheme } from '../theme/useTheme';
import { updateStore, useUpdateGate } from './updateStore';
import { APP_VERSION } from './version';

// Серверден келетін қысқа icon атауларын Iconsax Bulk глифтеріне байлаймыз.
const RELEASE_GLYPH: Record<string, GlyphName> = {
  scanner: 'scan-barcode',
  map: 'location',
  shield: 'shield-tick',
  spark: 'magic-star',
  bolt: 'flash',
  palette: 'sun',
  chat: 'messages-2',
  database: 'data-2',
  store: 'shop',
  bell: 'notification',
  gift: 'lovely',
  book: 'book-open',
  check: 'verify',
  download: 'import-arrow-01',
  refresh: 'refresh-circle',
  info: 'info-circle',
  snow: 'snow',
  globe: 'global',
  eye: 'eye',
  box: 'box',
  clock: 'clock',
};

const DEFAULT_TINTS: Record<string, Tint> = {
  green: 'green', blue: 'blue', amber: 'amber', violet: 'violet',
  teal: 'teal', orange: 'orange', red: 'red', pink: 'pink', slate: 'slate',
};

function BrandEmblem({ fg, bg }: { fg: string; bg: string }) {
  return (
    <View style={[styles.emblemBox, { backgroundColor: bg }]}>
      <Svg width={16} height={16} viewBox="0 0 24 24" fill="none">
        <Path
          d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"
          stroke={fg}
          strokeWidth={2.2}
          strokeLinecap="round"
        />
        <Path
          d="M8.5 12.3l2.2 2.2 4.8-5"
          stroke={fg}
          strokeWidth={2.2}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </Svg>
    </View>
  );
}

export function UpdateGate() {
  const { visible, info, checking, offlineError } = useUpdateGate();
  const { c, scheme } = useTheme();
  const insets = useSafeAreaInsets();
  const prefs = usePrefs();
  const isForce = info?.mode === 'force';

  // Тіл өзгерсе және терезе ашық тұрса, жаңалықтарды жаңа тілде қайта оқимыз.
  useEffect(() => {
    if (visible) void updateStore.check(true);
  }, [prefs.lang, visible]);

  // Міндетті жаңарту кезінде Android «Артқа» түймесімен экраннан шығып кетуге болмайды.
  useEffect(() => {
    if (!visible || !isForce) return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => sub.remove();
  }, [visible, isForce]);

  if (!visible || !info) return null;

  const tints = TINTS[scheme];
  const tileAlpha = TILE_ALPHA[scheme];
  const isSoft = info.mode === 'soft';

  const title = info.title || (isSoft ? t('update.titleSoft') : t('update.titleForce'));
  const subtitle = info.subtitle || (isSoft ? t('update.subSoft') : t('update.subForce'));
  const targetVersion = info.latest_version || '';
  const items = info.items.length > 0
    ? info.items
    : [
        { icon: 'spark', tint: 'green', title: t('update.fallback1Title'), desc: t('update.fallback1Desc') },
        { icon: 'shield', tint: 'orange', title: t('update.fallback2Title'), desc: t('update.fallback2Desc') },
      ];

  const handlePrimary = () => {
    if (offlineError || !info.update_url) {
      void updateStore.check(true);
      return;
    }
    Linking.openURL(info.update_url).catch(() => {
      void updateStore.check(true);
    });
  };

  const primaryLabel = offlineError
    ? t('update.retry')
    : info.update_url.includes('play.google.com') || info.update_url.includes('apps.apple.com') || info.update_url.startsWith('market://') || info.update_url.startsWith('itms-apps://')
      ? t('update.ctaNow')
      : t('update.ctaDownload');

  const footnote = offlineError
    ? t('update.footOffline')
    : isForce
      ? t('update.footForce')
      : t('update.footSoft');

  return (
    <Animated.View
      entering={show}
      style={[styles.overlay, { backgroundColor: c.bgBase, paddingTop: Math.max(insets.top, 16) }]}
      accessibilityViewIsModal
    >
      {/* Жоғарғы бренд және нұсқа жолағы */}
      <View style={styles.topRow}>
        <View style={styles.brandRow}>
          <BrandEmblem fg={c.brandSoftFg} bg={c.brandSoft} />
          <Text style={[type.heading, { color: c.textPrimary }]}>Halal ma?</Text>
        </View>
        {targetVersion ? (
          <View style={[styles.verPill, { backgroundColor: c.bgSurface, borderColor: c.borderDefault }]}>
            <Text style={[type.label, { color: c.textSecondary }]}>v{APP_VERSION}</Text>
            <Glyph name="arrow-right-02-linear" color={c.textTertiary} size={12} />
            <Text style={[type.labelStrong, { color: c.brandSoftFg }]}>v{targetVersion}</Text>
          </View>
        ) : null}
      </View>

      {/* Негізгі мазмұн */}
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Бас тақырып және иконка */}
        <View style={styles.hero}>
          <View style={[styles.heroTile, { backgroundColor: c.brandSoft }]}>
            <Glyph name="import-arrow-01" color={c.brandPrimary} size={32} />
            <View style={[styles.heroBadge, { backgroundColor: c.brandPrimary }]}>
              <Text style={[type.micro, { color: c.textOnBrand, fontWeight: '700' }]}>
                {targetVersion ? `v${targetVersion.split('.').slice(0, 2).join('.')}` : 'NEW'}
              </Text>
            </View>
          </View>
          <Text style={[type.display, styles.heroTitle, { color: c.textPrimary }]}>{title}</Text>
          <Text style={[type.body, styles.heroSub, { color: c.textSecondary }]}>{subtitle}</Text>
        </View>

        {/* Интернетсіз ескертпе баннері */}
        {offlineError ? (
          <View style={[styles.offlineCard, { backgroundColor: c.warnBg }]}>
            <Glyph name="cloud-cross" color={c.warnFg} size={20} />
            <View style={styles.offlineTextWrap}>
              <Text style={[type.labelStrong, { color: c.warnFg }]}>{t('update.offlineTitle')}</Text>
              <Text style={[type.label, { color: c.warnFg, marginTop: 2 }]}>{t('update.offlineDesc')}</Text>
            </View>
          </View>
        ) : null}

        {/* «Жаңартуда не бар?» карточкасы */}
        <View style={[styles.notesCard, { backgroundColor: c.bgSurface, borderColor: c.borderDefault }]}>
          <View style={styles.notesHeader}>
            <Text style={[type.labelStrong, { color: c.textTertiary, textTransform: 'uppercase', letterSpacing: 0.4 }]}>
              {t('update.whatsNew')}
            </Text>
            {info.size_mb ? (
              <Text style={[type.label, { color: c.textTertiary }]}>
                {t('update.sizeMeta', { mb: info.size_mb })}
              </Text>
            ) : null}
          </View>

          <View style={styles.notesList}>
            {items.map((item, idx) => {
              const glyph = RELEASE_GLYPH[item.icon] ?? 'magic-star';
              const tintKey = DEFAULT_TINTS[item.tint] ?? 'green';
              const fg = tints[tintKey];
              const bg = `${fg}${tileAlpha}`;
              return (
                <View key={`${item.title}-${idx}`} style={styles.noteRow}>
                  <View style={[styles.noteTile, { backgroundColor: bg }]}>
                    <Glyph name={glyph} color={fg} size={20} />
                  </View>
                  <View style={styles.noteText}>
                    <Text style={[type.bodyStrong, { color: c.textPrimary }]}>{item.title}</Text>
                    {item.desc ? (
                      <Text style={[type.label, { color: c.textSecondary, marginTop: 2, lineHeight: 18 }]}>
                        {item.desc}
                      </Text>
                    ) : null}
                  </View>
                </View>
              );
            })}
          </View>
        </View>

        {/* Деректер сақталатыны туралы сенім жолағы */}
        <View style={[styles.reassureBar, { backgroundColor: c.brandSoft }]}>
          <Glyph name="shield-tick" color={c.brandSoftFg} size={18} />
          <Text style={[type.label, styles.reassureText, { color: c.brandSoftFg }]}>
            {t('update.reassurance')}
          </Text>
        </View>
      </ScrollView>

      {/* Төменгі бекітілген батырма аймағы */}
      <View
        style={[
          styles.footer,
          {
            backgroundColor: c.bgBase,
            borderTopColor: c.borderDefault,
            paddingBottom: Math.max(insets.bottom, 16) + 4,
          },
        ]}
      >
        <Pressable
          onPress={handlePrimary}
          disabled={checking}
          accessibilityRole="button"
          style={({ pressed }) => [
            styles.primaryBtn,
            { backgroundColor: c.tonalBg, opacity: checking ? 0.7 : dimmed(pressed) },
          ]}
        >
          {checking ? (
            <AppLoader size="sm" color={c.tonalFg} />
          ) : (
            <Glyph name={offlineError ? 'refresh-circle' : 'import-arrow-01'} color={c.tonalFg} size={20} />
          )}
          <Text style={[type.heading, { color: c.tonalFg }]}>{primaryLabel}</Text>
        </Pressable>

        {isSoft ? (
          <Pressable
            onPress={() => updateStore.dismiss()}
            accessibilityRole="button"
            style={({ pressed }) => [styles.laterBtn, { opacity: dimmed(pressed) }]}
          >
            <Text style={[type.bodyStrong, { color: c.textSecondary }]}>{t('update.later')}</Text>
          </Pressable>
        ) : null}

        <Text style={[type.label, styles.footnote, { color: c.textTertiary }]}>{footnote}</Text>
      </View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  overlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    zIndex: 9999,
    elevation: 99,
  },
  topRow: {
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 6,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  brandRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  emblemBox: {
    width: 28,
    height: 28,
    borderRadius: radius.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  verPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
    borderWidth: 1,
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 24,
    gap: 16,
  },
  hero: {
    alignItems: 'center',
    gap: 8,
    paddingTop: 4,
  },
  heroTile: {
    width: 64,
    height: 64,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  heroBadge: {
    position: 'absolute',
    top: -4,
    right: -6,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: radius.pill,
  },
  heroTitle: {
    textAlign: 'center',
  },
  heroSub: {
    textAlign: 'center',
    maxWidth: 320,
  },
  offlineCard: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    padding: 14,
    borderRadius: radius.md,
  },
  offlineTextWrap: {
    flex: 1,
  },
  notesCard: {
    borderRadius: radius.lg,
    borderWidth: 1,
    padding: 16,
    gap: 14,
  },
  notesHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  notesList: {
    gap: 14,
  },
  noteRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 12,
  },
  noteTile: {
    width: 40,
    height: 40,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  noteText: {
    flex: 1,
    paddingTop: 1,
  },
  reassureBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: radius.md,
  },
  reassureText: {
    flex: 1,
    fontWeight: '500',
  },
  footer: {
    paddingHorizontal: 20,
    paddingTop: 12,
    borderTopWidth: 1,
    gap: 10,
  },
  primaryBtn: {
    height: 52,
    borderRadius: 16,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  laterBtn: {
    height: 40,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  footnote: {
    textAlign: 'center',
  },
});
