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

/** Start the song in the user's Spotify at a given moment. */
export function playTrackFrom(
  spotifyTrackId: string,
  positionMs: number,
): Promise<{ playing: boolean }> {
  return apiFetch(`/tracks/${spotifyTrackId}/play`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ position_ms: positionMs }),
  });
}

/** Pause whatever the user's Spotify is playing. */
export function pausePlayback(): Promise<{ playing: boolean }> {
  return apiFetch("/tracks/pause", { method: "POST" });
}
