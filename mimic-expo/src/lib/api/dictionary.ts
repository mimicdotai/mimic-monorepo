import { apiFetch } from "./client";

/** One kanji of a Japanese word, as KANJIDIC describes it. */
export type KanjiInfo = {
  kanji: string;
  meanings: string[];
  /** Readings borrowed from Chinese (katakana) and native ones (hiragana). */
  on: string[];
  kun: string[];
  /** School year it is taught in (1-6); 8 for the other everyday kanji. */
  grade: number | null;
  strokes: number | null;
};

const kanjiCache = new Map<string, KanjiInfo[]>();
const HAS_KANJI = /[\u3400-\u9fff\uf900-\ufaff]/;

/** The kanji of a word, explained. Nothing is asked for a word without kanji, or on an older server. */
export async function fetchKanji(text: string): Promise<KanjiInfo[]> {
  if (!HAS_KANJI.test(text)) {
    return [];
  }
  const known = kanjiCache.get(text);
  if (known) {
    return known;
  }
  const answer = await apiFetch<{ kanji: KanjiInfo[] }>(
    `/dictionary/kanji?text=${encodeURIComponent(text)}`,
  );
  if (kanjiCache.size > 500) {
    kanjiCache.clear();
  }
  kanjiCache.set(text, answer.kanji);
  return answer.kanji;
}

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
