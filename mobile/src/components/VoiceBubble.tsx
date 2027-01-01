import React, { useCallback, useEffect, useRef, useState } from 'react';
import { LayoutChangeEvent, Pressable, Text, View } from 'react-native';
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { useTheme } from '../theme/useTheme';
import { type } from '../theme/type';
import { dimmed } from '../theme/motion';
import { Icon } from './Icon';
import { haptic } from '../theme/haptics';
import { formatDuration } from '../voice/useVoice';

export type VoiceAttachment = {
  uri: string;
  durationMs: number;
  mime?: string;
  peaks?: number[];
};

const DEFAULT_PEAKS = [
  0.24, 0.42, 0.68, 0.52, 0.34, 0.78, 0.92, 0.64,
  0.46, 0.30, 0.58, 0.85, 0.72, 0.44, 0.66, 0.90,
  0.76, 0.50, 0.36, 0.62, 0.80, 0.56, 0.38, 0.26,
];

// Бір уақытта тек бір аудио көпіршігі ойнайды: басқасын басқанда алдыңғысы үзіледі.
let stopActivePlayer: (() => void) | null = null;

export const VoiceBubble = React.memo(function VoiceBubble({
  audio,
  held,
  onLongPress,
}: {
  audio: VoiceAttachment;
  held?: boolean;
  onLongPress?: () => void;
}) {
  const { c } = useTheme();
  const player = useAudioPlayer(audio.uri, { updateInterval: 80 });
  const status = useAudioPlayerStatus(player);
  const [waveWidth, setWaveWidth] = useState(148);
  const myStopRef = useRef<() => void>(() => {});

  const playing = !!status.playing;
  const totalSec = status.duration > 0 ? status.duration : Math.max(0.5, audio.durationMs / 1000);
  const currentSec = Math.min(totalSec, Math.max(0, status.currentTime || 0));
  const progress = totalSec > 0 ? Math.min(1, Math.max(0, currentSec / totalSec)) : 0;
  const peaks = audio.peaks?.length ? audio.peaks : DEFAULT_PEAKS;

  myStopRef.current = () => {
    try {
      player.pause();
    } catch {
      /* еленбейді */
    }
  };

  useEffect(() => {
    if (status.didJustFinish) {
      try {
        player.pause();
        void player.seekTo(0);
      } catch {
        /* еленбейді */
      }
      if (stopActivePlayer === myStopRef.current) stopActivePlayer = null;
    }
  }, [status.didJustFinish, player]);

  useEffect(() => {
    return () => {
      if (stopActivePlayer === myStopRef.current) stopActivePlayer = null;
    };
  }, []);

  const togglePlay = useCallback(async () => {
    haptic.soft();
    if (playing) {
      player.pause();
      if (stopActivePlayer === myStopRef.current) stopActivePlayer = null;
      return;
    }
    if (stopActivePlayer && stopActivePlayer !== myStopRef.current) {
      stopActivePlayer();
    }
    stopActivePlayer = myStopRef.current;
    try {
      await setAudioModeAsync({
        allowsRecording: false,
        playsInSilentMode: true,
        shouldRouteThroughEarpiece: false,
      });
    } catch {
      /* еленбейді */
    }
    if (status.didJustFinish || (totalSec > 0 && currentSec >= totalSec - 0.15)) {
      await player.seekTo(0);
    }
    player.play();
  }, [currentSec, player, playing, status.didJustFinish, totalSec]);

  const onWaveLayout = useCallback((e: LayoutChangeEvent) => {
    const w = e.nativeEvent.layout.width;
    if (w > 20) setWaveWidth(w);
  }, []);

  const seekAt = useCallback((locationX: number) => {
    if (waveWidth <= 0 || totalSec <= 0) return;
    const ratio = Math.min(1, Math.max(0, locationX / waveWidth));
    haptic.tick();
    void player.seekTo(ratio * totalSec);
  }, [player, totalSec, waveWidth]);

  const shownMs = playing || currentSec > 0.05 ? currentSec * 1000 : audio.durationMs;

  return (
    <Pressable
      onLongPress={onLongPress}
      delayLongPress={350}
      style={{
        minWidth: 216,
        maxWidth: '82%',
        backgroundColor: held ? c.bubbleHeld : c.bubbleUser,
        borderRadius: 20,
        paddingVertical: 10,
        paddingHorizontal: 12,
        flexDirection: 'row',
        alignItems: 'center',
        gap: 10,
      }}
    >
      <Pressable
        onPress={() => void togglePlay()}
        hitSlop={6}
        accessibilityRole="button"
        accessibilityLabel={playing ? 'pause' : 'play'}
        style={({ pressed }) => ({
          width: 36,
          height: 36,
          borderRadius: 18,
          backgroundColor: c.brandPrimary,
          alignItems: 'center',
          justifyContent: 'center',
          opacity: dimmed(pressed),
        })}
      >
        <Icon name={playing ? 'pause' : 'play'} color={c.textOnBrand} size={16} />
      </Pressable>

      <View style={{ flex: 1, gap: 4 }}>
        <Pressable
          onLayout={onWaveLayout}
          onPress={(e) => seekAt(e.nativeEvent.locationX)}
          hitSlop={6}
          style={{
            height: 24,
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 2,
          }}
        >
          {peaks.map((pk, idx) => {
            const barPos = (idx + 0.5) / peaks.length;
            const active = barPos <= progress;
            return (
              <View
                key={idx}
                style={{
                  width: 3,
                  height: Math.max(4, Math.round(4 + pk * 18)),
                  borderRadius: 1.5,
                  backgroundColor: active ? c.brandPrimary : c.textTertiary,
                  opacity: active ? 1 : 0.35,
                }}
              />
            );
          })}
        </Pressable>
        <Text
          style={{
            ...type.micro,
            fontSize: 11.5,
            color: c.textSecondary,
            fontVariant: ['tabular-nums'],
          }}
        >
          {formatDuration(shownMs)}
        </Text>
      </View>
    </Pressable>
  );
});
