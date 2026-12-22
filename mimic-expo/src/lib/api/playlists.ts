import * as WebBrowser from "expo-web-browser";

import { API_BASE_URL, APP_AUTH_REDIRECT_URI } from "../config";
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
  /** False: the lyrics have no timings, so the song can be read but not played along. */
  has_timings?: boolean | null;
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

/** A cover kept on Mimic's own server can arrive as a path; make it a full address. */
export function fullImageUrl(imageUrl: string | null | undefined): string | null {
  if (!imageUrl) {
    return null;
  }
  return imageUrl.startsWith("/") ? `${API_BASE_URL}${imageUrl}` : imageUrl;
}

/** Whether the playlist was made in Mimic, not brought in from a music service. */
export function isMadeInMimic(playlist: Pick<Playlist, "spotify_id">): boolean {
  return playlist.spotify_id.startsWith("mimic.");
}

export async function fetchPlaylists(): Promise<Playlist[]> {
  const playlists = await apiFetch<Playlist[]>("/playlists");
  return playlists.map((playlist) => ({ ...playlist, image_url: fullImageUrl(playlist.image_url) }));
}

export async function fetchPlaylist(playlistId: string): Promise<PlaylistDetail> {
  const playlist = await apiFetch<PlaylistDetail>(`/playlists/${playlistId}`);
  return { ...playlist, image_url: fullImageUrl(playlist.image_url) };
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

export type GeneratorOptions = {
  language: string | null;
  language_name: string;
  tag_groups: { name: string; tags: string[] }[];
  levels: { value: string; label: string; hint: string }[];
  /** Mimic's own covers, the study language's first. */
  covers: { language: string; image_url: string }[];
  /** How many songs Mimic can choose from for this language. */
  pool_size: number;
  min_songs: number;
  max_songs: number;
  default_songs: number;
};

export type GeneratedTrack = {
  spotify_track_id: string;
  name: string;
  artists: string[];
  image_url: string | null;
  /** The picked tags this song fits. */
  tags: string[];
};

export type GeneratedPlaylist = {
  name: string;
  tracks: GeneratedTrack[];
  /** How many of the songs fit at least one picked tag. */
  matched: number;
  new_words: number;
  pool_size: number;
  /** More songs are still being looked up on the server. */
  searching?: boolean;
};

/** What can be picked when asking Mimic to build a playlist. */
export async function fetchGeneratorOptions(): Promise<GeneratorOptions> {
  const options = await apiFetch<GeneratorOptions>("/playlists/generate/options");
  return {
    ...options,
    covers: options.covers.map((cover) => ({
      ...cover,
      image_url: fullImageUrl(cover.image_url) ?? cover.image_url,
    })),
  };
}

/** Pick songs for the choices. Nothing is saved until saveGeneratedPlaylist. */
export function generatePlaylist(choices: {
  tags: string[];
  level: string;
  count: number;
  seed: number;
}): Promise<GeneratedPlaylist> {
  return apiFetch<GeneratedPlaylist>("/playlists/generate", {
    method: "POST",
    body: JSON.stringify(choices),
  });
}

/** Send a picture (JPEG, base64) to use as the cover; returns its id and address. */
export async function uploadPlaylistCover(
  imageBase64: string,
): Promise<{ cover_id: string; image_url: string }> {
  const cover = await apiFetch<{ cover_id: string; image_url: string }>("/playlists/generate/cover", {
    method: "POST",
    body: JSON.stringify({ image_base64: imageBase64 }),
  });
  return { ...cover, image_url: fullImageUrl(cover.image_url) ?? cover.image_url };
}

/** How saving a copy to the person's own music service went. */
export type PlaylistExport = {
  status: "saved" | "needs_permission" | "limit" | "failed";
  service: "spotify" | "apple_music" | "youtube_music";
  added: number;
  total: number;
};

export async function saveGeneratedPlaylist(body: {
  track_ids: string[];
  tags: string[];
  cover_language?: string | null;
  cover_id?: string | null;
  also_save_to_service?: boolean;
}): Promise<{ playlist: Playlist; export: PlaylistExport | null }> {
  const saved = await apiFetch<{ playlist: Playlist; export?: PlaylistExport | null }>(
    "/playlists/generate/save",
    { method: "POST", body: JSON.stringify(body) },
  );
  return {
    playlist: { ...saved.playlist, image_url: fullImageUrl(saved.playlist.image_url) },
    export: saved.export ?? null,
  };
}

/** Copy a playlist made in Mimic to the person's own music service. */
export function exportGeneratedPlaylist(playlistId: string): Promise<PlaylistExport> {
  return apiFetch<PlaylistExport>(`/playlists/${playlistId}/export`, { method: "POST" });
}

/**
 * Ask Google to let Mimic add playlists to YouTube Music. Opens Google's page in the browser;
 * the person stays signed in to Mimic either way.
 */
export async function allowYouTubePlaylists(): Promise<
  { type: "granted" } | { type: "cancel" } | { type: "error"; message: string }
> {
  const { url } = await apiFetch<{ url: string }>(
    `/auth/google/playlist-access?redirect_uri=${encodeURIComponent(APP_AUTH_REDIRECT_URI)}`,
  );
  const result = await WebBrowser.openAuthSessionAsync(url, APP_AUTH_REDIRECT_URI);
  if (result.type !== "success") {
    return { type: "cancel" };
  }
  const answer = new URL(result.url).searchParams;
  if (answer.get("playlists") === "granted") {
    return { type: "granted" };
  }
  return {
    type: "error",
    message: answer.get("error_description") ?? "Google did not allow it.",
  };
}

/** Remove a playlist made in Mimic. */
export function deleteGeneratedPlaylist(playlistId: string): Promise<void> {
  return apiFetch<void>(`/playlists/${playlistId}`, { method: "DELETE" });
}
