import { apiFetch } from "./client";

/** A sentence made from the learner's saved words. */
export type PracticeSentence = {
  text: string;
  translation: string;
  romanization: string | null;
  /** The saved words the sentence was made around. */
  words: { word: string; meaning: string }[];
};

export type PracticeSentences = {
  language: string | null;
  sentences: PracticeSentence[];
  /** Why there are none. */
  reason: "no_language" | "few_words" | "unavailable" | null;
  saved_words: number;
};

/** New sentences made from the words saved in the study language. */
export function fetchPracticeSentences(): Promise<PracticeSentences> {
  return apiFetch<PracticeSentences>("/practice/sentences");
}

/** A line of one of the learner's songs that holds a word. */
export type LyricPlace = {
  spotify_track_id: string;
  track_name: string;
  artist_name: string;
  line: string;
  /** The word as it stands in the line. */
  found: string;
};

export type WordSentence = {
  language: string;
  /** The word in the study language; empty when no sentence could be made. */
  word: string;
  reading: string | null;
  sentence: string;
  translation: string;
  romanization: string | null;
  lyrics: LyricPlace[];
};

/** A word typed in English: a sentence that uses it, and where the learner's songs sing it. */
export function fetchWordSentence(english: string): Promise<WordSentence> {
  return apiFetch<WordSentence>("/practice/sentence", {
    method: "POST",
    body: JSON.stringify({ english }),
  });
}
