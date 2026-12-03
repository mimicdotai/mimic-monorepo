import { useSyncExternalStore } from "react";

/** Which music service the signed-in account uses. */
export type MusicService = "spotify" | "apple_music";

const APPLE_MUSIC_ID_PREFIX = "am.";

// Spotify until told otherwise: every account made before Apple sign-in existed is a Spotify one.
let current: MusicService = "spotify";
const listeners = new Set<() => void>();

export function setMusicService(service: MusicService | null | undefined): void {
  const next: MusicService = service === "apple_music" ? "apple_music" : "spotify";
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

/**
 * Whether Mimic can start this song at a chosen moment. Only Spotify lets another app do
 * that, so it needs a Spotify account and a Spotify song.
 */
export function canPlayInSong(service: MusicService, trackId: string | null | undefined): boolean {
  return service === "spotify" && !isAppleMusicTrack(trackId);
}

/** The icon and name to show next to the account, per service. */
export function musicServiceBadge(service: MusicService): { icon: "spotify" | "apple"; name: string } {
  return service === "apple_music"
    ? { icon: "apple", name: "Apple Music" }
    : { icon: "spotify", name: "Spotify" };
}
