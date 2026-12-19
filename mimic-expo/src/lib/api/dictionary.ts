import { apiFetch } from "./client";

export type DictionaryWord = {
  word: string;
  key: string;
  romanization?: string | null;
  kind?: string | null;
  meaning?: string | null;
  /** How many of your songs the word is sung in. */
  songs: number;
  lines: number;
  /** True when you already have a card for it. */
  saved: boolean;
};

export type Dictionary = {
  language: string;
  total_songs: number;
  total_words: number;
  words: DictionaryWord[];
};

export type DictionarySong = {
  spotify_track_id: string;
  name: string;
  artists: string[];
  lines: string[];
  /** The word as it is sung in each line (笑ってた for 笑う), in the same order as `lines`. */
  sung?: string[];
};

export type DictionaryWordPage = DictionaryWord & {
  language: string;
  /** The dictionary form, when the word is sung in another form (있다 for 있어). */
  base?: string | null;
  found_in: DictionarySong[];
};

function query(params: Record<string, string | null | undefined>): string {
  const parts = Object.entries(params)
    .filter(([, value]) => value)
    .map(([name, value]) => `${name}=${encodeURIComponent(value as string)}`);
  return parts.length ? `?${parts.join("&")}` : "";
}

/** The words sung most across your songs in a language. */
export function fetchDictionary(language?: string | null): Promise<Dictionary> {
  return apiFetch<Dictionary>(`/dictionary${query({ language })}`);
}

/** One word, and the songs and lines it is sung in. */
export function fetchDictionaryWord(
  word: string,
  language?: string | null,
): Promise<DictionaryWordPage> {
  return apiFetch<DictionaryWordPage>(`/dictionary/word${query({ word, language })}`);
}
