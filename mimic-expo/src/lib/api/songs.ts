import { apiFetch } from "./client";

/** A song found by searching, or offered as a popular one. */
export type FoundSong = {
  spotify_track_id: string;
  name: string;
  artists: string[];
  album_name: string | null;
  duration_ms: number | null;
  /** False: lyrics have not been looked up yet; `prepareSong` does that. */
  has_lyrics: boolean;
  /** In one of the learner's playlists other than the one of found songs. */
  in_library: boolean;
  /** In the learner's playlist of found songs, where it can be taken out again. */
  saved: boolean;
  /** False: the lyrics have no timings, so the song can be read but not played along. */
  has_timings?: boolean | null;
};

export type FoundSongs = {
  language: string;
  songs: FoundSong[];
  /** With the popular songs: the ones the learner has kept from searching. */
  found?: FoundSong[];
  /** With the popular songs: the kinds of music the list can be narrowed to. */
  kinds?: string[];
};

export type PrepareStatus =
  | "ready"
  | "no_lyrics"
  | "other_language"
  | "unknown_song"
  | "try_again";

/** Songs in the study language whose title or artist holds what was typed. */
export function searchSongs(query: string): Promise<FoundSongs> {
  return apiFetch<FoundSongs>(`/songs/search?q=${encodeURIComponent(query)}`);
}

/** Popular songs with lyrics in the study language, new ones first; of one kind of music if given. */
/** An artist's songs with lyrics in the language being learned. */
export function fetchArtistSongs(artist: string): Promise<FoundSongs> {
  return apiFetch<FoundSongs>(`/songs/artist?name=${encodeURIComponent(artist)}`);
}

export function fetchPopularSongs(kind?: string | null): Promise<FoundSongs> {
  return apiFetch<FoundSongs>(
    kind ? `/songs/popular?kind=${encodeURIComponent(kind)}` : "/songs/popular",
  );
}

/** Looks the song's lyrics up if needed and says whether it can be studied. */
export function prepareSong(spotifyTrackId: string): Promise<{ status: PrepareStatus }> {
  return apiFetch<{ status: PrepareStatus }>(
    `/songs/${encodeURIComponent(spotifyTrackId)}/prepare`,
    { method: "POST" },
  );
}

/** Keeps the song in the learner's playlist of found songs. */
export function saveSong(
  spotifyTrackId: string,
): Promise<{ playlist_id: string; playlist_name: string }> {
  return apiFetch<{ playlist_id: string; playlist_name: string }>(
    `/songs/${encodeURIComponent(spotifyTrackId)}/save`,
    { method: "POST" },
  );
}

/** Takes the song out of the learner's playlist of found songs. */
export function removeSavedSong(spotifyTrackId: string): Promise<void> {
  return apiFetch<void>(`/songs/${encodeURIComponent(spotifyTrackId)}/save`, {
    method: "DELETE",
  });
}
