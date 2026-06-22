import { apiFetch } from "./client";

export type TrackLyricsDetail = {
  body: string;
  language: string | null;
  musixmatch_track_id: number | null;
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

export type TrackMeaning = {
  spotify_track_id: string;
  track_name: string;
  artist_name: string;
  language: string;
  meaning: string;
  cached: boolean;
  model_name: string | null;
  created_at: string;
};

export function fetchTrackMeaning(
  spotifyTrackId: string,
  language?: string,
): Promise<TrackMeaning> {
  const params = new URLSearchParams();
  if (language) {
    params.set("language", language);
  }

  const query = params.toString();
  const encodedId = encodeURIComponent(spotifyTrackId);

  return apiFetch<TrackMeaning>(
    `/tracks/${encodedId}/meaning${query ? `?${query}` : ""}`,
  );
}
