import { Alert, Linking } from "react-native";


import { ApiError } from "../api/client";
import { pausePlayback, playTrackFrom } from "../api/tracks";

export function formatTimestamp(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

/** Play the song in Spotify starting at the given moment, explaining what to do if it can't. */
export async function playSongMoment(spotifyTrackId: string, positionMs: number): Promise<boolean> {
  // Start a moment early so the line isn't clipped.
  const startMs = Math.max(0, positionMs - 500);
  const label = formatTimestamp(positionMs);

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
  try {
    await pausePlayback();
  } catch {
    Alert.alert("Could not pause", "Spotify did not respond. Pause it in the Spotify app.");
  }
}
