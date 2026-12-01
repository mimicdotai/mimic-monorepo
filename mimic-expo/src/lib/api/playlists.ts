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
};

export type PlaylistDetail = Playlist & {
  preferred_language: string | null;
  tracks: PlaylistTrack[];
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
