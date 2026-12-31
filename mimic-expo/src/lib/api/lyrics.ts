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
  /** False: the lyrics may not be translated, so no translation is offered. */
  translation_available?: boolean;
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
  /** The song's title in English, when it differs from the title. */
  title_translation?: string | null;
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

export type LyricWordToken = {
  text: string;
  /** Dictionary form, used for look-ups. */
  base: string;
  reading: string | null;
  tappable: boolean;
  /** False for particles and endings, which have no word of their own in a translation. */
  content: boolean;
  /** Word class ("noun", "verb", ...), when the server knows it. Japanese only for now. */
  kind?: string | null;
  /** How easy the word is to look up, when the server rates it itself (Chinese). */
  ease?: string | null;
};

export type LyricsTokens = {
  spotify_track_id: string;
  language: string | null;
  lines: { source: string; tokens: LyricWordToken[] }[];
};

/** Japanese lyric lines split into real words. Empty for other languages. */
export function fetchLyricsTokens(spotifyTrackId: string): Promise<LyricsTokens> {
  return apiFetch<LyricsTokens>(
    `/lyrics/${encodeURIComponent(spotifyTrackId)}/tokens`,
  );
}

export type LyricsRomanization = {
  spotify_track_id: string;
  language: string | null;
  lines: { source: string; text: string }[];
};

/** Each lyric line in Latin letters (romaji, pinyin, ...). Empty for Latin-script languages. */
export function fetchLyricsRomanization(spotifyTrackId: string): Promise<LyricsRomanization> {
  return apiFetch<LyricsRomanization>(
    `/lyrics/${encodeURIComponent(spotifyTrackId)}/romanization`,
  );
}

export type TextRange = { start: number; end: number };

export type WordMatch = {
  word: string;
  /** Present on servers that understand phrase selections. */
  kind?: "word" | "phrase";
  dictionary_form: string | null;
  reading: string | null;
  meaning: string | null;
  highlights: TextRange[];
  /** The line in Latin letters, and where the selection sits in it. Newer servers only. */
  romanization_line?: string | null;
  romanization_highlights?: TextRange[];
};

/** Meaning of a lyric word or phrase and where the line's English translation says it. */
export function matchWord(body: {
  language: string;
  word: string;
  base_form?: string;
  translation?: string;
  /** The lyric line the word came from. */
  line?: string;
  /** The line's text before the selection, which tells a repeated word apart. */
  prefix?: string;
  /** "phrase" when several neighbouring words were selected together. */
  kind?: "word" | "phrase";
}): Promise<WordMatch> {
  return apiFetch<WordMatch>("/lyrics/word-match", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export type LyricsTimings = {
  spotify_track_id: string;
  synced: boolean;
  lines: { text: string; start_ms: number }[];
};

/** When each line is sung. Empty when the track has no time-stamped lyrics. */
export function fetchLyricsTimings(spotifyTrackId: string): Promise<LyricsTimings> {
  return apiFetch<LyricsTimings>(`/lyrics/${spotifyTrackId}/timings`);
}

export type LyricsWordTypes = {
  spotify_track_id: string;
  language: string | null;
  /** Word class by word, keyed lower-cased without surrounding punctuation. */
  kinds: Record<string, string>;
  /** How easy each word is to look up: "clear", "several" or "unknown". Missing on older servers. */
  ease?: Record<string, string>;
  /** Words still being looked up; ask again in a few seconds while above zero. */
  pending: number;
};

/** Word classes for a song whose lines are split on spaces (every language but Japanese). */
export function fetchLyricsWordTypes(spotifyTrackId: string): Promise<LyricsWordTypes> {
  return apiFetch<LyricsWordTypes>(
    `/lyrics/${encodeURIComponent(spotifyTrackId)}/word-types`,
  );
}
