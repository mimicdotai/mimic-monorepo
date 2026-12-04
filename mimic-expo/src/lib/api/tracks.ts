import {
  isAppleMusicPlayerActive,
  isAppleMusicTrackId,
  pauseAppleMusic,
  playAppleMusicFrom,
  resolveAppleMusicSong,
} from "../appleMusic/player";
import { getMusicService } from "../music/service";
import {
  isYouTubePlayerActive,
  isYouTubeTrack,
  finishYouTubeClip,
  playYouTubeFrom,
  youTubeVideoId,
} from "../youtube/player";
import { apiFetch } from "./client";

export type TrackLyricsDetail = {
  body: string;
  language: string | null;
  provider: string;
  synced_at: string | null;
};

export type Track = {
  spotify_track_id: string;
  name: string;
  artists: string[];
  album_name: string | null;
  duration_ms: number | null;
  spotify_uri: string | null;
  lyrics: TrackLyricsDetail;
};

export type TracksListResponse = {
  total: number;
  language: string | null;
  tracks: Track[];
};

export function fetchTracks(language?: string): Promise<TracksListResponse> {
  const query = language
    ? `?language=${encodeURIComponent(language)}`
    : "";

  return apiFetch<TracksListResponse>(`/tracks${query}`);
}

/**
 * Whether a song is played by the app's Apple Music player: an Apple Music song, or for an
 * Apple Music account a song stored under its Spotify id (a starter playlist).
 */
export function playsOnAppleMusic(trackId: string): boolean {
  if (isAppleMusicTrackId(trackId)) {
    return true;
  }
  return getMusicService() === "apple_music" && !isYouTubeTrack(trackId);
}

/** Which player was asked to play last, so "pause" reaches the right one. */
let lastPlayer: "spotify" | "youtube" | "apple" = "spotify";

/**
 * Start the song at a given moment: in the user's Spotify, or for a YouTube Music or Apple
 * Music song in the app's own player for that service.
 */
export async function playTrackFrom(
  spotifyTrackId: string,
  positionMs: number,
): Promise<{ playing: boolean }> {
  if (isYouTubeTrack(spotifyTrackId)) {
    if (isAppleMusicPlayerActive()) {
      pauseAppleMusic();
    }
    lastPlayer = "youtube";
    await playYouTubeFrom(youTubeVideoId(spotifyTrackId), positionMs);
    return { playing: true };
  }
  if (playsOnAppleMusic(spotifyTrackId)) {
    if (isYouTubePlayerActive()) {
      finishYouTubeClip();
    }
    lastPlayer = "apple";
    await playAppleMusicFrom(await resolveAppleMusicSong(spotifyTrackId), positionMs);
    return { playing: true };
  }
  lastPlayer = "spotify";
  return apiFetch(`/tracks/${spotifyTrackId}/play`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ position_ms: positionMs }),
  });
}

/** Pause whatever was asked to play last: one of the app's own players, or Spotify. */
export async function pausePlayback(): Promise<{ playing: boolean }> {
  if (lastPlayer === "apple") {
    pauseAppleMusic();
    return { playing: false };
  }
  if (lastPlayer === "youtube" || isYouTubePlayerActive()) {
    finishYouTubeClip();
    return { playing: false };
  }
  return apiFetch("/tracks/pause", { method: "POST" });
}
