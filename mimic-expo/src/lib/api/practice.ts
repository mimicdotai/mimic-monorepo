import { apiFetch } from "./client";

/** A sentence made from the learner's saved words, cut into pieces to put in order. */
export type PracticeSentence = {
  /** The words of the sentence in the right order. */
  pieces: string[];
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
