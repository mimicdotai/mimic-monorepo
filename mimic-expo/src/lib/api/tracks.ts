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
 * Start the song at a given moment: in the user's Spotify, or for a YouTube Music song in
 * the app's own YouTube player.
 */
export async function playTrackFrom(
  spotifyTrackId: string,
  positionMs: number,
): Promise<{ playing: boolean }> {
  if (isYouTubeTrack(spotifyTrackId)) {
    await playYouTubeFrom(youTubeVideoId(spotifyTrackId), positionMs);
    return { playing: true };
  }
  return apiFetch(`/tracks/${spotifyTrackId}/play`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ position_ms: positionMs }),
  });
}

/** Pause whatever is playing: the app's YouTube player if it is up, otherwise Spotify. */
export async function pausePlayback(): Promise<{ playing: boolean }> {
  if (isYouTubePlayerActive()) {
    finishYouTubeClip();
    return { playing: false };
  }
  return apiFetch("/tracks/pause", { method: "POST" });
}
