import { apiFetch } from "./client";

export type Lyrics = {
  spotify_track_id: string;
  track_name: string;
  artist_name: string;
  lyrics_provider: string;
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

export type LyricLineTranslation = {
  source: string;
  translation: string | null;
};

export type LyricsTranslation = {
  spotify_track_id: string;
  source_language: string | null;
  target_language: string;
  status: "ready" | "same_language";
  partial: boolean;
  lines: LyricLineTranslation[];
  cached: boolean;
};

/** English translation of each unique lyric line. The first request for a track can take a while. */
export function fetchLyricsTranslation(
  spotifyTrackId: string,
  signal?: AbortSignal,
): Promise<LyricsTranslation> {
  return apiFetch<LyricsTranslation>(
    `/lyrics/${encodeURIComponent(spotifyTrackId)}/translation`,
    { signal },
  );
}

export function syncLyrics(): Promise<LyricsSyncResult> {
  return apiFetch<LyricsSyncResult>("/lyrics/sync", { method: "POST" });
}
