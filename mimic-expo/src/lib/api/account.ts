import { apiFetch } from "./client";

export type FlashcardSettings = {
  new_words_per_day: number;
  new_phrases_per_day: number;
  max_reviews_per_day: number;
  show_reading_on_question: boolean;
  autoplay_pronunciation: boolean;
  /** Type the meaning before the card turns over. */
  type_answer: boolean;
};

export const DEFAULT_FLASHCARD_SETTINGS: FlashcardSettings = {
  new_words_per_day: 10,
  new_phrases_per_day: 5,
  max_reviews_per_day: 50,
  show_reading_on_question: true,
  autoplay_pronunciation: false,
  type_answer: false,
};

// Kept for the app session so the review screen does not wait for it on every card.
let cached: FlashcardSettings | null = null;

export function getCachedFlashcardSettings(): FlashcardSettings {
  return cached ?? DEFAULT_FLASHCARD_SETTINGS;
}

export async function fetchFlashcardSettings(): Promise<FlashcardSettings> {
  const settings = await apiFetch<FlashcardSettings>("/auth/me/flashcard-settings");
  cached = { ...DEFAULT_FLASHCARD_SETTINGS, ...settings };
  return cached;
}

export async function updateFlashcardSettings(
  settings: FlashcardSettings,
): Promise<FlashcardSettings> {
  cached = settings;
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
