import { apiFetch } from "./client";

export type Playlist = {
  id: string;
  spotify_id: string;
  name: string;
  description: string | null;
  spotify_uri: string | null;
  public: boolean;
  collaborative: boolean;
  track_count: number;
  image_url: string | null;
  synced_at: string | null;
};

export type PlaylistTrack = {
  id: string;
  spotify_track_id: string;
  name: string;
  artists: string[];
  album_name: string | null;
  duration_ms: number | null;
  spotify_uri: string | null;
  position: number;
  added_at: string | null;
  lyrics_language: string | null;
  /** Different meaningful words in the song, and how many the learner has a card for. */
  words_total?: number;
  words_known?: number;
};

/** A song of a playlist that cannot be shown for the study language, and why. */
export type TrackWithoutLyrics = {
  name: string;
  artists: string[];
  reason: "pending" | "not_found" | "instrumental" | "other_language";
};

export type PlaylistDetail = Playlist & {
  preferred_language: string | null;
  tracks: PlaylistTrack[];
  tracks_without_lyrics?: TrackWithoutLyrics[];
  /** How many songs are still waiting for their lyrics to be looked up. */
  lyrics_pending?: number;
};

export type SyncResult = {
  playlists_synced: number;
  tracks_synced: number;
  playlists_removed: number;
  playlists_skipped: number;
  synced_at: string;
};

export function fetchPlaylists(): Promise<Playlist[]> {
  return apiFetch<Playlist[]>("/playlists");
}

export function fetchPlaylist(playlistId: string): Promise<PlaylistDetail> {
  return apiFetch<PlaylistDetail>(`/playlists/${playlistId}`);
}

export function syncPlaylists(): Promise<SyncResult> {
  return apiFetch<SyncResult>("/playlists/sync", { method: "POST" });
}

export type StarterPlaylist = {
  available: boolean;
  spotify_id: string | null;
  name: string | null;
  description: string | null;
  image_url: string | null;
  saves: number | null;
  track_count: number | null;
  /** The first few songs. Missing on older servers. */
  tracks?: { name: string; artists: string[]; image_url: string | null }[];
};

/** The playlist suggested during onboarding for the chosen study language. */
export function fetchStarterPlaylist(): Promise<StarterPlaylist> {
  return apiFetch<StarterPlaylist>("/playlists/starter");
}

export function saveStarterPlaylist(): Promise<{ saved: boolean; tracks_synced: number }> {
  return apiFetch("/playlists/starter/save", { method: "POST" });
}
