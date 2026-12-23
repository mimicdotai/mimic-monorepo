import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { useWindowDimensions, type LayoutChangeEvent, type ScrollView } from "react-native";

import { usePlaybackValue } from "../playback/clock";
import { cancelClipPause, pauseSpotify, playSongMoment } from "../spotify/playMoment";

export type LineStart = { lineId: string; startMs: number };

/** What the lyrics need to follow the song: the line being sung and the play button. */
export type FollowAlong = {
  available: boolean;
  playing: boolean;
  /** Paused part-way: the button takes the song up again where it stood. */
  paused: boolean;
  activeLineId: string | null;
  onToggle: () => void;
  /** The lyrics report where the line being sung is, measured from their own top. */
  onActiveLineY: (y: number, place?: "middle") => void;
};

/** The song starts a little before its first line, so the line is not missed. */
const LEAD_IN_MS = 3000;
/** The line lights up a touch early: reading takes a moment. */
const EARLY_MS = 250;

/**
 * Follow-along lyrics: plays the whole song, lights up the line being sung and keeps it on
 * screen. ``lineStarts`` says when each shown line is sung; empty when that is not known or
 * the song cannot be played from here.
 */
export function useFollowAlong({
  spotifyTrackId,
  lineStarts,
  scrollRef,
  onBeforePlay,
}: {
  spotifyTrackId: string | undefined;
  lineStarts: LineStart[];
  scrollRef: RefObject<ScrollView | null>;
  onBeforePlay?: () => void;
}) {
  const { height } = useWindowDimensions();
  const ordered = useMemo(
    () => [...lineStarts].sort((a, b) => a.startMs - b.startMs),
    [lineStarts],
  );
  const playing = usePlaybackValue(spotifyTrackId, (ms) => ms !== null);
  // Where the song is, kept for the pause button.
  const positionMs = useRef<number | null>(null);
  const [pausedAtMs, setPausedAtMs] = useState<number | null>(null);
  useEffect(() => {
    setPausedAtMs(null);
  }, [spotifyTrackId]);
  useEffect(() => {
    // Anything that starts playing (the song again, one line, a repeat) ends the pause.
    if (playing) {
      setPausedAtMs(null);
    }
  }, [playing]);
  const lineAt = useCallback(
    (ms: number) => {
      let found: string | null = null;
      for (const line of ordered) {
        if (line.startMs > ms + EARLY_MS) {
          break;
        }
        found = line.lineId;
      }
      return found;
    },
    [ordered],
  );
  const sungLineId = usePlaybackValue(spotifyTrackId, (ms) => {
    if (ms === null) {
      return null;
    }
    positionMs.current = ms;
    return lineAt(ms);
  });
  // While paused the line the song stopped on stays lit.
  const activeLineId = sungLineId ?? (pausedAtMs !== null ? lineAt(pausedAtMs) : null);

  // Where the lyrics sit inside the scrolling page.
  const lyricsTop = useRef(0);
  const onLyricsLayout = useCallback((event: LayoutChangeEvent) => {
    lyricsTop.current = event.nativeEvent.layout.y;
  }, []);
  const onActiveLineY = useCallback(
    (y: number, place?: "middle") => {
      // A bit above the middle, clear of the player panel at the top. A line opened from
      // elsewhere has its word selected, and the buttons that brings cover the bottom of
      // the screen: the middle of what is left is higher up.
      scrollRef.current?.scrollTo({
        y: Math.max(0, lyricsTop.current + y - height * (place === "middle" ? 0.3 : 0.4)),
        animated: true,
      });
    },
    [height, scrollRef],
  );

  const firstMs = ordered[0]?.startMs ?? null;
  const onToggle = useCallback(() => {
    if (!spotifyTrackId || firstMs === null) {
      return;
    }
    onBeforePlay?.();
    if (playing) {
      setPausedAtMs(positionMs.current);
      void pauseSpotify();
      return;
    }
    cancelClipPause();
    const from = pausedAtMs ?? Math.max(0, firstMs - LEAD_IN_MS);
    setPausedAtMs(null);
    void playSongMoment(spotifyTrackId, from);
  }, [firstMs, onBeforePlay, pausedAtMs, playing, spotifyTrackId]);

  const follow: FollowAlong = {
    available: firstMs !== null,
    playing,
    paused: !playing && pausedAtMs !== null,
    activeLineId,
    onToggle,
    onActiveLineY,
  };
  return { follow, onLyricsLayout };
}
