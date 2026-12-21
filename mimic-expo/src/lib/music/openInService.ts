import { Linking } from "react-native";

import { resolveAppleMusicSong } from "../appleMusic/player";
import {
  isAppleMusicTrack,
  isYouTubeMusicTrack,
  type MusicService,
} from "./service";

/** Which streaming app a song opens in: the one it is stored for, else the account's own. */
export function streamingServiceOf(service: MusicService, trackId: string): MusicService {
  if (isYouTubeMusicTrack(trackId)) {
    return "youtube_music";
  }
  if (isAppleMusicTrack(trackId)) {
    return "apple_music";
  }
  // A song stored under its Spotify id: an Apple Music account looks it up on Apple Music.
  return service === "apple_music" ? "apple_music" : "spotify";
}

/** The song's page on the streaming service, or null when it has none (an uploaded file). */
export async function streamingLink(service: MusicService, trackId: string): Promise<string | null> {
  const target = streamingServiceOf(service, trackId);
  if (target === "youtube_music") {
    return `https://music.youtube.com/watch?v=${encodeURIComponent(trackId.slice(3))}`;
  }
  if (target === "apple_music") {
    if (isAppleMusicTrack(trackId) && !/^am\.\d+$/.test(trackId)) {
      return null; // a song from the person's own library, not in Apple's catalogue
    }
    const songId = await resolveAppleMusicSong(trackId);
    return `https://music.apple.com/song/${encodeURIComponent(songId)}`;
  }
  return `https://open.spotify.com/track/${encodeURIComponent(trackId)}`;
}

/** Opens the song in the streaming app (or its website). False when that could not be done. */
export async function openInStreaming(service: MusicService, trackId: string): Promise<boolean> {
  try {
    const link = await streamingLink(service, trackId);
    if (!link) {
      return false;
    }
    await Linking.openURL(link);
    return true;
  } catch {
    return false;
  }
}
