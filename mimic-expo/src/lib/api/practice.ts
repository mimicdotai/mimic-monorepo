import { apiFetch } from "./client";

/** A sentence made from the learner's saved words. */
export type PracticeSentence = {
  text: string;
  translation: string;
  romanization: string | null;
  /** The saved words the sentence was made around. */
  words: { word: string; meaning: string }[];
  /** The sentence word by word. Newer servers only. */
  parts?: SentenceWord[];
};

export type PracticeSentences = {
  language: string | null;
  sentences: PracticeSentence[];
  /** Why there are none. */
  reason: "no_language" | "few_words" | "unavailable" | null;
  saved_words: number;
  /** The kinds of sentences that can be asked for, and the kind these are. Newer servers only. */
  topics?: string[];
  topic?: string | null;
};

/** New sentences made from the words saved in the study language. */
export function fetchPracticeSentences(topic?: string | null): Promise<PracticeSentences> {
  return apiFetch<PracticeSentences>(
    topic ? `/practice/sentences?topic=${encodeURIComponent(topic)}` : "/practice/sentences",
  );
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

/** One word of a built sentence. */
export type SentenceWord = {
  /** The word as written in the sentence, and its dictionary form. */
  text: string;
  base: string;
  reading: string | null;
  meaning: string;
  /** Lines of the learner's songs that hold the word; empty when none does. */
  lyrics: LyricPlace[];
  has_card: boolean;
};

/** What stands in place of a song on a card made from a built sentence. */
export const SENTENCE_SOURCE_ID = "mimic.sentence";

export type WordSentence = {
  language: string;
  /** The word in the study language; empty when no sentence could be made. */
  word: string;
  reading: string | null;
  sentence: string;
  translation: string;
  romanization: string | null;
  lyrics: LyricPlace[];
  /** The sentence word by word. Newer servers only. */
  words?: SentenceWord[];
};

/** A card for a word that is in none of the learner's songs, with the sentence as its example. */
export function saveSentenceCard(body: {
  word: string;
  reading: string | null;
  meaning: string;
  sentence: string;
  translation: string;
  /** One of the learner's own word decks; left out for the built-in Vocabulary deck. */
  deck_id?: string;
}): Promise<{ id: string; created: boolean }> {
  return apiFetch<{ id: string; created: boolean }>("/practice/cards", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** A word typed in English: a sentence that uses it, and where the learner's songs sing it. */
export function fetchWordSentence(english: string): Promise<WordSentence> {
  return apiFetch<WordSentence>("/practice/sentence", {
    method: "POST",
    body: JSON.stringify({ english }),
  });
}
