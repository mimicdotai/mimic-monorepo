import { Alert, Linking } from "react-native";


import { ApiError } from "../api/client";
import { usePlaybackValue } from "../playback/clock";
import { pausePlayback, playsOnAppleMusic, playTrackFrom } from "../api/tracks";
import {
  APPLE_MUSIC_SETTINGS_URL,
  AppleMusicExplicitError,
  AppleMusicPlaybackError,
} from "../appleMusic/player";
import { reportSpeechFailure, speakText } from "../flashcards/audio";
import {
  closeYouTubePlayer,
  isYouTubeTrack,
  YouTubeEmbedBlockedError,
  YouTubePlaybackError,
  youTubeVideoId,
} from "../youtube/player";

/** The line being played, so it can be read aloud when the song itself cannot be played. */
export type SpokenLine = { text: string; language?: string | null };

/**
 * The video cannot play inside Mimic. Offer the same moment in YouTube itself, and the line
 * read by the phone's voice when the line is known.
 */
function offerOtherWays(trackId: string, startMs: number, spoken?: SpokenLine): void {
  closeYouTubePlayer();
  const seconds = Math.floor(startMs / 1000);
  const address = `https://www.youtube.com/watch?v=${encodeURIComponent(youTubeVideoId(trackId))}&t=${seconds}s`;
  const line = spoken?.text.trim();
  Alert.alert(
    "Can't play this inside Mimic",
    `The owner of this video doesn't allow it to be played inside other apps. You can open it in YouTube at ${formatTimestamp(startMs)}${line ? ", or hear the line read aloud" : ""}.`,
    [
      { text: "Not now", style: "cancel" },
      ...(line
        ? [
            {
              text: "Read it aloud",
              onPress: () => {
                speakText(line, spoken?.language).catch(() => reportSpeechFailure());
              },
            },
          ]
        : []),
      {
        text: "Open in YouTube",
        onPress: () => {
          Linking.openURL(address).catch(() => {});
        },
      },
    ],
  );
}

export function formatTimestamp(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

/** Songs played by a player inside the app, which reports the moment it really starts. */
function playsInsideMimic(trackId: string): boolean {
  return isYouTubeTrack(trackId) || playsOnAppleMusic(trackId);
}

/** Play the song in Spotify starting at the given moment, explaining what to do if it can't. */
export async function playSongMoment(
  spotifyTrackId: string,
  positionMs: number,
  spoken?: SpokenLine,
): Promise<boolean> {
  // Start a moment early so the line isn't clipped.
  const startMs = Math.max(0, positionMs - 500);
  const label = formatTimestamp(positionMs);

  if (playsInsideMimic(spotifyTrackId)) {
    try {
      await playTrackFrom(spotifyTrackId, startMs);
      return true;
    } catch (error) {
      const known = error instanceof YouTubePlaybackError || error instanceof AppleMusicPlaybackError;
      // A newer tap or the close button ended this one: nothing to explain.
      const silent = known && /Another line was started|player was closed/.test(error.message);
      if (error instanceof YouTubeEmbedBlockedError) {
        offerOtherWays(spotifyTrackId, startMs, spoken);
      } else if (error instanceof AppleMusicExplicitError) {
        Alert.alert("Allow explicit songs", error.message, [
          { text: "Not now", style: "cancel" },
          {
            text: "Open settings",
            onPress: () => {
              Linking.openURL(APPLE_MUSIC_SETTINGS_URL).catch(() => {});
            },
          },
        ]);
      } else if (!silent) {
        Alert.alert(
          "Can't play this line",
          known ? error.message : "The song could not be played. Please try again.",
        );
      }
      return false;
    }
  }

  try {
    await playTrackFrom(spotifyTrackId, startMs);
    return true;
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 0;
    const detail = error instanceof ApiError ? error.message : "";

    if (status === 409) {
      // Spotify isn't running anywhere: open it on the song, then the user can tap again.
      Linking.openURL(`spotify:track:${spotifyTrackId}`).catch(() =>
        Linking.openURL(`https://open.spotify.com/track/${spotifyTrackId}`).catch(() => {}),
      );
      // Once Spotify is up it can be told to jump; keep trying for a few seconds.
      for (let attempt = 0; attempt < 8; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 1500));
        try {
          await playTrackFrom(spotifyTrackId, startMs);
          return true;
        } catch (retryError) {
          if (!(retryError instanceof ApiError) || retryError.status !== 409) {
            break;
          }
        }
      }
      Alert.alert(
        "Spotify isn't ready",
        `Open Spotify, then come back and tap again to jump to ${label}.`,
      );
      return false;
    }

    if (status === 403) {
      Alert.alert(
        "Can't jump to this moment",
        detail.includes("premium")
          ? "Spotify only lets Premium accounts start a song at a chosen moment."
          : "Spotify needs your permission to control playback. Log out and log in again, then try once more.",
      );
      return false;
    }

    Alert.alert("Playback failed", "Spotify could not start the song. Please try again.");
    return false;
  }
}

/** Pause Spotify; quietly does nothing if it cannot. */
export async function pauseSpotify(): Promise<void> {
  cancelClipPause();
  try {
    await pausePlayback();
  } catch {
    Alert.alert("Could not pause", "Spotify did not respond. Pause it in the Spotify app.");
  }
}

/** Used when the song gives no end for a line (its last line, or no timings loaded). */
const FALLBACK_CLIP_MS = 5000;
const MIN_CLIP_MS = 1500;
const MAX_CLIP_MS = 20000;
/** Spotify takes a moment to start; without this the end of the line would be cut off. */
const CLIP_LATENCY_MS = 1500;

let clipTimer: ReturnType<typeof setTimeout> | null = null;
/** The single line asked for with "Play line", while it is the thing playing. */
let playedLine: { trackId: string; startMs: number } | null = null;

/** Whether this line, asked for with "Play line", is playing now: its button then pauses. */
export function useLinePlaying(trackId: string | null | undefined, startMs: number | null): boolean {
  return usePlaybackValue(
    trackId,
    (ms) => ms !== null && playedLine?.trackId === trackId && playedLine?.startMs === startMs,
  );
}

/** Forget a pending automatic pause (a new clip, a manual pause, or continuous play). */
export function cancelClipPause(): void {
  playedLine = null;
  if (clipTimer) {
    clearTimeout(clipTimer);
    clipTimer = null;
  }
}

/** How long a line lasts, from its start to the start of whatever is sung next. */
export function clipLengthMs(startMs: number, endMs: number | null): number {
  const length = endMs !== null && endMs > startMs ? endMs - startMs : FALLBACK_CLIP_MS;
  return Math.min(Math.max(length, MIN_CLIP_MS), MAX_CLIP_MS);
}

/**
 * When a line that was asked for at ``askedAt`` is over. Counted from the request, since the
 * line starts around then and not when the server's answer comes back. Single plays and
 * repeats both use this, so they stop at the same point of the song.
 */
export function clipEndsAt(askedAt: number, startMs: number, endMs: number | null): number {
  return askedAt + clipLengthMs(startMs, endMs) + CLIP_LATENCY_MS;
}

/** The half second every play starts early, so the first word is not clipped. */
const LEAD_IN_MS = 500;

/**
 * The time to count a line's length from. Spotify starts some time after it is asked, so its
 * clock runs from the request. The YouTube player reports the moment it really starts, so
 * for a YouTube song the clock runs from now, which is when that report came in.
 */
export function clipClock(spotifyTrackId: string, askedAt: number): number {
  return playsInsideMimic(spotifyTrackId) ? Date.now() - CLIP_LATENCY_MS + LEAD_IN_MS : askedAt;
}

/**
 * Play just one lyric line: start the song at the line and pause Spotify when the line ends
 * (about five seconds later when the song does not say where it ends).
 */
export async function playLineClip(
  spotifyTrackId: string,
  startMs: number,
  endMs: number | null,
  spoken?: SpokenLine,
): Promise<void> {
  cancelClipPause();
  const askedAt = Date.now();
  const line = { trackId: spotifyTrackId, startMs };
  playedLine = line;
  if (!(await playSongMoment(spotifyTrackId, startMs, spoken))) {
    if (playedLine === line) {
      playedLine = null;
    }
    return;
  }
  const stopAt = clipEndsAt(clipClock(spotifyTrackId, askedAt), startMs, endMs);
  clipTimer = setTimeout(
    () => {
      clipTimer = null;
      pausePlayback().catch(() => {});
    },
    Math.max(stopAt - Date.now(), 300),
  );
}
