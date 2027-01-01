import React, { useEffect, useState } from 'react';
import { Alert, Pressable, ScrollView, Text, View } from 'react-native';
import { useTheme } from '../src/theme/useTheme';
import { Icon } from '../src/components/Icon';
import { useHue } from '../src/theme/hue';
import { t } from '../src/i18n';
import { Group, ProfileTopBar, Row, StatCard } from '../src/profile/ProfileParts';
import { offlineStore, useOffline } from '../src/offline';
import { prefsStore, usePrefs } from '../src/prefs';
import { api } from '../src/api/client';
import { type } from '../src/theme/type';
import { haptic } from '../src/theme/haptics';
import { UpdateIcon } from '../src/profile/UpdateIcon';

const stamp = (iso: string | number) => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()}, ${p(d.getHours())}:${p(d.getMinutes())}`;
};

const fmtNum = (n?: number | null) =>
  typeof n === 'number' && Number.isFinite(n) ? String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00A0') : '—';

export default function DataScreen() {
  const { c } = useTheme();
  const hue = useHue();
  const prefs = usePrefs();
  const off = useOffline();
  const [server, setServer] = useState<Awaited<ReturnType<typeof api.manifest>> | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const check = () => api.manifest().then((m) => { setServer(m); setFailed(false); return m; }).catch(() => { setFailed(true); return null; });
  useEffect(() => { check(); }, []);

  const download = async () => {
    if (busy) return;
    if (!offlineStore.supported) { Alert.alert(t('data.noWeb')); return; }
    setBusy(true);
    try { await offlineStore.download(); await check(); haptic.success(); } catch { haptic.error(); Alert.alert(t('data.fail')); }
    setBusy(false);
  };
  const update = async () => {
    if (off) { await download(); return; }
    setBusy(true);
    const m = await check();
    setBusy(false);
    if (m) haptic.success();
    else { haptic.error(); Alert.alert(t('data.fail')); }
  };
  const stale = !!(off && server && server.version > off.version);
  const size = off ? `${(off.bytes / 1024 / 1024).toFixed(1)} MB` : '~2 MB';
  const counts = server?.counts;
  return (
    <View style={{ flex: 1, backgroundColor: c.bgBase }}>
      <ProfileTopBar title={t('data.title')} />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 20, paddingBottom: 32, gap: 16 }}>
        <View style={{ borderRadius: 18, backgroundColor: c.bgSurface, padding: 16, gap: 8 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
            <Icon name={failed || stale ? 'alert' : 'ok'} color={hue(failed || stale ? 'alert' : 'ok', c.textPrimary)} />
            <Text style={{ flex: 1, ...type.heading, color: c.textPrimary }}>{t(failed ? 'data.noNet' : stale ? 'data.stale' : 'data.fresh')}</Text>
          </View>
          {server?.updated_at ? <Text style={{ ...type.label, color: c.textSecondary }}>{t('data.last', { d: stamp(server.updated_at) })}</Text> : null}
          {typeof counts?.active === 'number' ? <Text style={{ ...type.label, color: c.textSecondary }}>{t('data.activeLine', { n: fmtNum(counts.active) })}</Text> : null}
          <Text style={{ ...type.label, color: c.textSecondary }}>{t('data.source')}</Text>
          <Text style={{ ...type.label, color: c.textTertiary }}>{t('data.maps')}</Text>
        </View>
        <View style={{ gap: 8 }}>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <StatCard flex icon="pin" tint="green" value={fmtNum(counts?.outlets)} label={t('data.outlets')} />
            <StatCard flex icon="store" tint="teal" value={fmtNum(counts?.companies ?? off?.companies)} label={t('data.companies')} />
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <StatCard flex icon="list" tint="amber" value={fmtNum(counts?.products)} label={t('data.products')} />
            <StatCard flex icon="additive" tint="blue" value={fmtNum(counts?.ingredients ?? off?.ingredients)} label={t('data.additives')} />
          </View>
        </View>
        <Group title={t('data.gOffline')}>
          <Row icon="cloud-download" tint="teal" label={t('data.download')} value={off ? t('data.saved', { d: stamp(off.savedAt).split(',')[0] }) : size} chevron onPress={download} />
          <Row icon="refresh-cw" tint="blue" label={t('data.auto')} toggle={prefs.autoData} onPress={() => { haptic.tick(); prefsStore.set({ autoData: !prefs.autoData }); }} />
          {off ? <Row icon="trash-2" tint="red" label={`${t('data.remove')} · ${size}`} danger onPress={() => { haptic.warning(); offlineStore.remove(); }} /> : <Row icon="clock" tint="slate" label={t('data.time')} value={t('data.timeVal')} />}
        </Group>
        <Text style={{ ...type.label, color: c.textTertiary, paddingHorizontal: 4 }}>{t('data.hint')}</Text>
        <Pressable onPress={update} disabled={busy} accessibilityRole="button" accessibilityState={{ busy }}
          style={({ pressed }) => ({ height: 50, borderRadius: 999, flexDirection: 'row', gap: 9, backgroundColor: c.brandSoft, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.6 : 1 })}>
          <UpdateIcon busy={busy} color={c.brandSoftFg} />
          <Text style={{ ...type.chatStrong, color: c.brandSoftFg }}>{t('data.now')}</Text>
        </Pressable>
      </ScrollView>
    </View>
  );
}
