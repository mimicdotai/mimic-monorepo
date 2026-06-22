import { apiFetch } from "./client";

export type Lyrics = {
  spotify_track_id: string;
  track_name: string;
  artist_name: string;
  musixmatch_track_id: number | null;
  lyrics_body: string | null;
  lyrics_language: string | null;
  status: string;
  synced_at: string | null;
};

export type LyricsSyncResult = {
  tracks_processed: number;
  lyrics_found: number;
  lyrics_missing: number;
  lyrics_failed: number;
  tracks_pending: number;
  synced_at: string;
};

export function fetchTrackLyrics(spotifyTrackId: string): Promise<Lyrics> {
  return apiFetch<Lyrics>(`/lyrics/${spotifyTrackId}`);
}

export function syncLyrics(): Promise<LyricsSyncResult> {
  return apiFetch<LyricsSyncResult>("/lyrics/sync", { method: "POST" });
}
