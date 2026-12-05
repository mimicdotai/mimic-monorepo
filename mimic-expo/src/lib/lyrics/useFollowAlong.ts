import { useCallback, useMemo, useRef, type RefObject } from "react";
import { useWindowDimensions, type LayoutChangeEvent, type ScrollView } from "react-native";

import { usePlaybackValue } from "../playback/clock";
import { cancelClipPause, pauseSpotify, playSongMoment } from "../spotify/playMoment";

export type LineStart = { lineId: string; startMs: number };

/** What the lyrics need to follow the song: the line being sung and the play button. */
export type FollowAlong = {
  available: boolean;
  playing: boolean;
  activeLineId: string | null;
  onToggle: () => void;
  /** The lyrics report where the line being sung is, measured from their own top. */
  onActiveLineY: (y: number) => void;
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
  const activeLineId = usePlaybackValue(spotifyTrackId, (ms) => {
    if (ms === null) {
      return null;
    }
    let found: string | null = null;
    for (const line of ordered) {
      if (line.startMs > ms + EARLY_MS) {
        break;
      }
      found = line.lineId;
    }
    return found;
  });

  // Where the lyrics sit inside the scrolling page.
  const lyricsTop = useRef(0);
  const onLyricsLayout = useCallback((event: LayoutChangeEvent) => {
    lyricsTop.current = event.nativeEvent.layout.y;
  }, []);
  const onActiveLineY = useCallback(
    (y: number) => {
      // A bit above the middle, clear of the player panel at the top.
      scrollRef.current?.scrollTo({
        y: Math.max(0, lyricsTop.current + y - height * 0.4),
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
      void pauseSpotify();
      return;
    }
    cancelClipPause();
    void playSongMoment(spotifyTrackId, Math.max(0, firstMs - LEAD_IN_MS));
  }, [firstMs, onBeforePlay, playing, spotifyTrackId]);

  const follow: FollowAlong = {
    available: firstMs !== null,
    playing,
    activeLineId,
    onToggle,
    onActiveLineY,
  };
  return { follow, onLyricsLayout };
}
