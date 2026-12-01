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
