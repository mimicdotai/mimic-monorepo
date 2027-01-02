import { useEffect, useSyncExternalStore } from "react";

import { apiFetch } from "./client";

export type FlashcardSettings = {
  new_words_per_day: number;
  new_phrases_per_day: number;
  max_reviews_per_day: number;
  /** New cards a day for a deck of the learner's own, by deck id. Missing on older servers. */
  deck_new_per_day?: Record<string, number>;
  /** Minutes a card being learned waits after Again and after Good. Missing on older servers. */
  learning_again_minutes?: number;
  learning_good_minutes?: number;
  /** Days a card waits after Easy. Missing on older servers. */
  easy_interval_days?: number;
  show_reading_on_question: boolean;
  autoplay_pronunciation: boolean;
  /** Type the meaning before the card turns over. */
  type_answer: boolean;
  /** Colour the words of a song's lyrics by word class. */
  show_word_types: boolean;
  /** Colour the words by how easy they are to look up instead. Missing on older servers. */
  show_word_ease?: boolean;
  /** Show the short how-to text above a song's lyrics. */
  show_lyrics_help: boolean;
  /** Also mark, in lyrics, words that have a card from another song. Missing on older servers. */
  highlight_known_words?: boolean;
  /** Play line and Say it buttons above the card button when a lyric is picked. */
  show_line_buttons?: boolean;
  /** AI and machine translation (DeepL) for this user. Missing on older servers (on). */
  machine_help?: boolean;
  /** The word in Latin letters on cards. Missing on older servers (shown). */
  show_card_romanization?: boolean;
  /** Percent chance of recalling a card that its next review is timed for. Newer servers only. */
  desired_retention?: number;
  /** Ask for the word from its meaning. Missing on older servers (off). */
  reverse_cards?: boolean;
  /** The lyric line on a card's question side. Hidden unless turned on. */
  show_card_lyric?: boolean;
  /** The line in Latin letters under each lyric line. Missing on older servers (hidden). */
  show_lyric_romanization?: boolean;
};

export const DEFAULT_FLASHCARD_SETTINGS: FlashcardSettings = {
  new_words_per_day: 10,
  new_phrases_per_day: 5,
  max_reviews_per_day: 50,
  deck_new_per_day: {},
  learning_again_minutes: 1,
  learning_good_minutes: 10,
  easy_interval_days: 4,
  show_reading_on_question: true,
  autoplay_pronunciation: false,
  type_answer: false,
  show_word_types: true,
  show_word_ease: false,
  show_lyrics_help: true,
  highlight_known_words: false,
  show_line_buttons: true,
  show_card_romanization: true,
  show_card_lyric: false,
  desired_retention: 90,
  reverse_cards: false,
  show_lyric_romanization: false,
  machine_help: true,
};

// Kept for the app session so the review screen does not wait for it on every card.
let cached: FlashcardSettings | null = null;
const settingsListeners = new Set<() => void>();
let settingsRequested = false;

function remember(settings: FlashcardSettings): void {
  cached = settings;
  settingsListeners.forEach((listener) => listener());
}

/**
 * The study settings for screens that only read them (the lyrics). Loads them once if nobody
 * has yet, and updates when they are changed in Settings.
 */
export function useFlashcardSettings(): FlashcardSettings {
  const settings = useSyncExternalStore(
    (listener) => {
      settingsListeners.add(listener);
      return () => settingsListeners.delete(listener);
    },
    getCachedFlashcardSettings,
    getCachedFlashcardSettings,
  );
  useEffect(() => {
    if (!cached && !settingsRequested) {
      settingsRequested = true;
      fetchFlashcardSettings().catch(() => {
        settingsRequested = false;
      });
    }
  }, []);
  return settings;
}

export function getCachedFlashcardSettings(): FlashcardSettings {
  return cached ?? DEFAULT_FLASHCARD_SETTINGS;
}

export async function fetchFlashcardSettings(): Promise<FlashcardSettings> {
  const settings = await apiFetch<FlashcardSettings>("/auth/me/flashcard-settings");
  const merged = { ...DEFAULT_FLASHCARD_SETTINGS, ...settings };
  remember(merged);
  return merged;
}

export async function updateFlashcardSettings(
  settings: FlashcardSettings,
): Promise<FlashcardSettings> {
  remember(settings);
  return apiFetch<FlashcardSettings>("/auth/me/flashcard-settings", {
    method: "PUT",
    body: JSON.stringify(settings),
  });
}

export type FeedbackCategory = "bug" | "idea" | "song_request" | "other";
export type FeedbackRating = "again" | "hard" | "good" | "easy";

export function sendFeedback(body: {
  category: FeedbackCategory | null;
  rating: FeedbackRating | null;
  message: string;
}): Promise<void> {
  return apiFetch<void>("/auth/me/feedback", { method: "POST", body: JSON.stringify(body) });
}

/** Permanently deletes the account and everything saved in it. */
export function deleteAccount(body: { reason: string | null; details: string }): Promise<void> {
  return apiFetch<void>("/auth/me/delete", { method: "POST", body: JSON.stringify(body) });
}
