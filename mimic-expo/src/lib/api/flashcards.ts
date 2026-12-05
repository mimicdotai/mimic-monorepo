import { apiFetch } from "./client";

export type FlashcardSelectionType = "word" | "verse";

export type GenerateFlashcardRequest = {
  spotify_track_id: string;
  selection_type: FlashcardSelectionType;
  selected_text: string;
  context_line: string;
  language?: string;
};

export type FlashcardDraftSource = {
  spotify_track_id: string;
  track_name: string;
  artist_name: string;
  lyric_snippet_start_ms: number | null;
  lyric_snippet_label: string | null;
};

export type FlashcardDraftAudio = {
  word_url: string | null;
  example_url: string | null;
  snippet_url: string | null;
};

export type FlashcardDraftResponse = {
  front_word: string;
  reading: string;
  meaning: string;
  example_lyric: string;
  example_translation: string;
  notes: string | null;
  source: FlashcardDraftSource;
  audio: FlashcardDraftAudio;
};

export type GenerateFlashcardResponse = {
  draft: FlashcardDraftResponse;
};

export type CreateFlashcardRequest = {
  spotify_track_id: string;
  selection_type: FlashcardSelectionType;
  front_word: string;
  reading: string;
  meaning: string;
  example_lyric: string;
  example_translation: string;
  language?: string;
  is_suspended: boolean;
  notes?: string | null;
  track_name?: string;
  artist_name?: string;
  lyric_snippet_start_ms?: number | null;
  lyric_snippet_label?: string | null;
  audio_word_url?: string | null;
  audio_example_url?: string | null;
  audio_snippet_url?: string | null;
};

export type CreateFlashcardResponse = {
  id: string;
  reps_completed: number;
  reps_total: number;
  created_at: string;
};

export type Flashcard = {
  id: string;
  spotify_track_id: string;
  selection_type: FlashcardSelectionType;
  front_word: string;
  reading: string | null;
  meaning: string;
  example_lyric: string;
  example_translation: string;
  notes: string | null;
  language: string;
  is_suspended: boolean;
  reps_completed: number;
  reps_total: number;
  /** Spaced-repetition stage. Optional so the app still works against an older server. */
  srs_state?: "new" | "learning" | "review" | "mastered";
  due_at?: string | null;
  source: FlashcardDraftSource;
  audio: FlashcardDraftAudio;
  created_at: string;
  updated_at: string;
};

export type FlashcardListResponse = {
  total: number;
  flashcards: Flashcard[];
};

export type FetchFlashcardsOptions = {
  language?: string;
  includeSuspended?: boolean;
};

export function fetchFlashcards(
  options: FetchFlashcardsOptions = {},
): Promise<FlashcardListResponse> {
  const params = new URLSearchParams();

  if (options.language) {
    params.set("language", options.language);
  }

  if (options.includeSuspended) {
    params.set("include_suspended", "true");
  }

  const query = params.toString();

  return apiFetch<FlashcardListResponse>(
    `/flashcards${query ? `?${query}` : ""}`,
  );
}

export type KeyWordsResponse = {
  created: { id: string; front_word: string; meaning: string }[];
};

/** Make cards for the song's key words in one go; answers with what was added. */
export function addKeyWords(spotifyTrackId: string): Promise<KeyWordsResponse> {
  return apiFetch<KeyWordsResponse>("/flashcards/key-words", {
    method: "POST",
    body: JSON.stringify({ spotify_track_id: spotifyTrackId }),
  });
}

export function generateFlashcard(
  request: GenerateFlashcardRequest,
): Promise<GenerateFlashcardResponse> {
  return apiFetch<GenerateFlashcardResponse>("/flashcards/generate", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function createFlashcard(
  request: CreateFlashcardRequest,
): Promise<CreateFlashcardResponse> {
  return apiFetch<CreateFlashcardResponse>("/flashcards", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/** Change a saved card's text or deck; its review schedule is kept. */
export function updateFlashcard(
  flashcardId: string,
  request: Pick<
    CreateFlashcardRequest,
    | "selection_type"
    | "front_word"
    | "reading"
    | "meaning"
    | "example_lyric"
    | "example_translation"
    | "is_suspended"
    | "notes"
  >,
): Promise<Flashcard> {
  return apiFetch<Flashcard>(`/flashcards/${encodeURIComponent(flashcardId)}`, {
    method: "PUT",
    body: JSON.stringify(request),
  });
}

export function deleteFlashcard(flashcardId: string): Promise<void> {
  return apiFetch<void>(`/flashcards/${encodeURIComponent(flashcardId)}`, {
    method: "DELETE",
  });
}

export type ReviewRating = "again" | "hard" | "good" | "easy";

export type FlashcardSrs = {
  srs_state: "new" | "learning" | "review" | "mastered";
  due_at: string;
  scheduled_label: string;
  review_count: number;
  last_rating: ReviewRating | null;
};

export type DailyDeck = {
  deck_type: "vocabulary" | "phrases";
  selection_type: FlashcardSelectionType;
  label: string;
  description: string;
  mastered: number;
  total: number;
  new: number;
  learning: number;
  review: number;
  due_today: number;
  reviewed_today: number;
  remaining_today: number;
};

export type DailyFlashcardsResponse = {
  date: string;
  language: string | null;
  decks: DailyDeck[];
};

export type ReviewQueueCard = {
  id: string;
  language: string;
  front_word: string;
  reading: string | null;
  meaning: string;
  example_lyric: string;
  example_translation: string;
  source: FlashcardDraftSource;
  audio: FlashcardDraftAudio;
  srs: FlashcardSrs;
};

export type ReviewSessionResponse = {
  selection_type: FlashcardSelectionType;
  deck_type: "vocabulary" | "phrases";
  label: string;
  due_today: number;
  reviewed_today: number;
  remaining_today: number;
  new: number;
  learning: number;
  review: number;
  queue: ReviewQueueCard[];
};

export type DeckProgress = {
  due_today: number;
  reviewed_today: number;
  remaining_today: number;
  new: number;
  learning: number;
  review: number;
  mastered?: number;
  total?: number;
};

export type SubmitReviewRequest = {
  rating: ReviewRating;
};

export type SubmitReviewResponse = {
  flashcard_id: string;
  rating: ReviewRating;
  srs_state: FlashcardSrs["srs_state"];
  due_at: string;
  scheduled_label: string;
  deck_progress: DeckProgress;
};

export function fetchDailyFlashcards(
  language?: string,
): Promise<DailyFlashcardsResponse> {
  const params = new URLSearchParams();
  if (language) {
    params.set("language", language);
  }

  const query = params.toString();

  return apiFetch<DailyFlashcardsResponse>(
    `/flashcards/daily${query ? `?${query}` : ""}`,
  );
}

export function fetchReviewSession(
  selectionType: FlashcardSelectionType,
  options: { language?: string; limit?: number } = {},
): Promise<ReviewSessionResponse> {
  const params = new URLSearchParams({ selection_type: selectionType });

  if (options.language) {
    params.set("language", options.language);
  }

  if (options.limit) {
    params.set("limit", String(options.limit));
  }

  return apiFetch<ReviewSessionResponse>(
    `/flashcards/review/session?${params.toString()}`,
  );
}

export function submitFlashcardReview(
  flashcardId: string,
  rating: ReviewRating,
): Promise<SubmitReviewResponse> {
  return apiFetch<SubmitReviewResponse>(`/flashcards/${flashcardId}/review`, {
    method: "POST",
    body: JSON.stringify({ rating }),
  });
}

export type ReviewStreak = {
  current_streak: number;
  /** Best run so far. Missing on older servers. */
  longest_streak?: number;
  reviews_today: number;
  reviewed_today: boolean;
  /** One missed day a week is forgiven. Missing on older servers. */
  freeze_available?: boolean;
  /** Days the user has opened the app; each unlocks the next reward. Missing on older servers. */
  days_active?: number;
  last_freeze_day?: string | null;
};

/** Days in a row with at least one card reviewed. */
export function fetchReviewStreak(): Promise<ReviewStreak> {
  return apiFetch<ReviewStreak>("/flashcards/streak");
}
