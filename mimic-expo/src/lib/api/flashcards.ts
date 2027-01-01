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
  /** The front in Latin letters; missing on older servers and for Latin-script languages. */
  romanization?: string | null;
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
  /** One of the user's own decks; left out for the built-in deck of the card's type. */
  deck_id?: string | null;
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
  /** The front in Latin letters; missing on older servers and for Latin-script languages. */
  romanization?: string | null;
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
  /** The user's own deck the card is in; null or missing for the built-in deck. */
  deck_id?: string | null;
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
    | "deck_id"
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

/**
 * "I know it" on a saved card: while known it is kept out of reviews, and it comes back with
 * the schedule it had. Nothing else on the card changes.
 */
export function setFlashcardKnown(flashcardId: string, known: boolean): Promise<void> {
  return apiFetch<void>(`/flashcards/${encodeURIComponent(flashcardId)}/known`, {
    method: "POST",
    body: JSON.stringify({ known }),
  });
}

/** What a learner can say is wrong with a card. */
export type CardProblem =
  | "meaning"
  | "reading"
  | "translation"
  | "note"
  | "word"
  | "other";

export type ReportCardRequest = {
  /** Left out for a card that is not saved yet. */
  flashcard_id?: string | null;
  language?: string | null;
  selection_type: FlashcardSelectionType;
  front_word: string;
  reading?: string | null;
  meaning: string;
  example_lyric: string;
  example_translation: string;
  notes?: string | null;
  spotify_track_id?: string | null;
  track_name?: string | null;
  artist_name?: string | null;
  problems: CardProblem[];
  comment: string;
  /** The meaning typed over the card's own, when sent from the edit screen. */
  corrected_meaning?: string | null;
  source: "review" | "card" | "draft" | "dictionary";
};

/** Tell us a card is wrong. The card itself is not changed. */
export function reportCard(request: ReportCardRequest): Promise<void> {
  return apiFetch<void>("/flashcards/report", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export type ReviewRating = "again" | "hard" | "good" | "easy";

export type FlashcardSrs = {
  srs_state: "new" | "learning" | "review" | "mastered";
  due_at: string;
  scheduled_label: string;
  review_count: number;
  last_rating: ReviewRating | null;
  /** When the card would come back for each answer. Missing on older servers. */
  next_labels?: Partial<Record<ReviewRating, string>>;
};

export type DailyDeck = {
  /** Set for a deck the user made; null or missing for the built-in deck of this type. */
  deck_id?: string | null;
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
  /** Today in cards, not answers: cards finished, and those plus the ones still to do. Newer servers only. */
  cards_done_today?: number;
  cards_today?: number;
};

export type DailyFlashcardsResponse = {
  date: string;
  language: string | null;
  /** The two built-in decks: every card that is not in a deck of the user's own. */
  decks: DailyDeck[];
  /** The decks the user made. Missing on servers that do not have them yet. */
  custom_decks?: DailyDeck[];
};

/** Every deck of the day: the built-in ones, then the user's own. */
export function allDailyDecks(daily: DailyFlashcardsResponse): DailyDeck[] {
  return [...daily.decks, ...(daily.custom_decks ?? [])];
}

export type UserDeck = {
  id: string;
  name: string;
  selection_type: FlashcardSelectionType;
  language: string;
};

/** The decks the user made for the language being studied. */
export function fetchUserDecks(language?: string): Promise<UserDeck[]> {
  const query = language ? `?language=${encodeURIComponent(language)}` : "";
  return apiFetch<UserDeck[]>(`/flashcards/decks${query}`);
}

export function createUserDeck(request: {
  name: string;
  selection_type: FlashcardSelectionType;
  language?: string;
}): Promise<UserDeck> {
  return apiFetch<UserDeck>("/flashcards/decks", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/** Every card of one deck back to new. Without a deck id: the built-in deck of that kind. */
export function resetDeckProgress(request: {
  selection_type: FlashcardSelectionType;
  deck_id?: string;
  language?: string;
}): Promise<{ cards: number }> {
  return apiFetch<{ cards: number }>("/flashcards/decks/reset", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function renameUserDeck(
  deckId: string,
  name: string,
): Promise<UserDeck> {
  return apiFetch<UserDeck>(`/flashcards/decks/${encodeURIComponent(deckId)}`, {
    method: "PUT",
    body: JSON.stringify({ name }),
  });
}

/** Remove a deck. Its cards are kept and go back to the built-in deck. */
export function deleteUserDeck(deckId: string): Promise<void> {
  return apiFetch<void>(`/flashcards/decks/${encodeURIComponent(deckId)}`, {
    method: "DELETE",
  });
}

export type ReviewQueueCard = {
  id: string;
  language: string;
  front_word: string;
  reading: string | null;
  /** The front in Latin letters; missing on older servers and for Latin-script languages. */
  romanization?: string | null;
  meaning: string;
  example_lyric: string;
  example_translation: string;
  /** Holds the "In this line: …" note for slang and idioms. */
  notes?: string | null;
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
  /** The rating buttons for this card the next time it comes up. Missing on older servers. */
  next_labels?: Partial<Record<ReviewRating, string>>;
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

export type PracticeDays = {
  language: string | null;
  /** Every card studied at least once. */
  all_cards: number;
  /** The days studied on, newest first, with the cards answered that day. */
  days: { date: string; cards: number }[];
};

/** One deck to practise: a built-in deck by its kind of card, or one of the learner's own. */
export type PracticeDeck = { selectionType?: FlashcardSelectionType; deckId?: string };

function practiceQuery(deck: PracticeDeck, day?: string | null): string {
  const params = new URLSearchParams();
  if (day) {
    params.set("day", day);
  }
  if (deck.deckId) {
    params.set("deck_id", deck.deckId);
  } else if (deck.selectionType) {
    params.set("selection_type", deck.selectionType);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function fetchPracticeDays(deck: PracticeDeck = {}): Promise<PracticeDays> {
  return apiFetch<PracticeDays>(`/flashcards/practice/days${practiceQuery(deck)}`);
}

/** The cards of one day ("2026-01-31"), or without a day every card studied so far. */
export function fetchPracticeCards(
  day: string | null,
  deck: PracticeDeck = {},
): Promise<{ cards: ReviewQueueCard[] }> {
  return apiFetch<{ cards: ReviewQueueCard[] }>(
    `/flashcards/practice/cards${practiceQuery(deck, day)}`,
  );
}

export function fetchReviewSession(
  selectionType: FlashcardSelectionType,
  options: { language?: string; limit?: number; deckId?: string } = {},
): Promise<ReviewSessionResponse> {
  const params = new URLSearchParams({ selection_type: selectionType });

  if (options.deckId) {
    params.set("deck_id", options.deckId);
  }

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
