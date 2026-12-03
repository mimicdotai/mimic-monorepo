import { useSyncExternalStore } from "react";

/** Which music service the signed-in account uses. */
export type MusicService = "spotify" | "apple_music" | "youtube_music";

const APPLE_MUSIC_ID_PREFIX = "am.";
const YOUTUBE_ID_PREFIX = "yt.";

// Spotify until told otherwise: every account made before Apple sign-in existed is a Spotify one.
let current: MusicService = "spotify";
const listeners = new Set<() => void>();

export function setMusicService(service: MusicService | null | undefined): void {
  const next: MusicService =
    service === "apple_music" || service === "youtube_music" ? service : "spotify";
  if (next !== current) {
    current = next;
    listeners.forEach((listener) => listener());
  }
}

export function getMusicService(): MusicService {
  return current;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useMusicService(): MusicService {
  return useSyncExternalStore(subscribe, getMusicService, getMusicService);
}

export function isAppleMusicTrack(trackId: string | null | undefined): boolean {
  return Boolean(trackId?.startsWith(APPLE_MUSIC_ID_PREFIX));
}

export function isYouTubeMusicTrack(trackId: string | null | undefined): boolean {
  return Boolean(trackId?.startsWith(YOUTUBE_ID_PREFIX));
}

/**
 * Whether Mimic can start this song at a chosen moment: a YouTube Music song plays in the
 * app's own YouTube player, and a Spotify song plays in Spotify for a Spotify account.
 * Apple Music offers neither.
 */
export function canPlayInSong(service: MusicService, trackId: string | null | undefined): boolean {
  if (isYouTubeMusicTrack(trackId)) {
    return true;
  }
  return service === "spotify" && !isAppleMusicTrack(trackId);
}

/** The icon and name to show next to the account, per service. */
export function musicServiceBadge(service: MusicService): {
  icon: "spotify" | "apple" | "youtube";
  name: string;
} {
  if (service === "apple_music") {
    return { icon: "apple", name: "Apple Music" };
  }
  if (service === "youtube_music") {
    return { icon: "youtube", name: "YouTube Music" };
  }
  return { icon: "spotify", name: "Spotify" };
}
