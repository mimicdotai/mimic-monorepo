import type { Flashcard } from "../api/flashcards";
import { isCardKnown } from "./knownCards";

export type FlashcardTrackGroupData = {
  spotifyTrackId: string;
  trackName: string;
  artistName: string;
  cards: Flashcard[];
};

export type FlashcardBrowseStats = {
  total: number;
  inProgress: number;
  completed: number;
};

/** A card is completed once spaced repetition has pushed it out to long intervals. */
export function isFlashcardComplete(card: Flashcard): boolean {
  if (card.srs_state) {
    return card.srs_state === "mastered";
  }
  return card.reps_completed >= card.reps_total;
}

export type FlashcardStatus = "New" | "Learning" | "Completed";

/** New until its first review, Completed once mastered, Learning in between. */
export function flashcardStatusLabel(card: Flashcard): FlashcardStatus {
  if (isFlashcardComplete(card)) {
    return "Completed";
  }
  return card.srs_state === "new" ? "New" : "Learning";
}

export function computeFlashcardStats(cards: Flashcard[]): FlashcardBrowseStats {
  const activeCards = cards.filter((card) => !isCardKnown(card));
  const completed = activeCards.filter(isFlashcardComplete).length;

  return {
    total: activeCards.length,
    inProgress: activeCards.length - completed,
    completed,
  };
}

export function groupFlashcardsByTrack(
  cards: Flashcard[],
): FlashcardTrackGroupData[] {
  const groups = new Map<string, FlashcardTrackGroupData>();

  for (const card of cards) {
    const existing = groups.get(card.spotify_track_id);

    if (existing) {
      existing.cards.push(card);
      continue;
    }

    groups.set(card.spotify_track_id, {
      spotifyTrackId: card.spotify_track_id,
      trackName: card.source.track_name,
      artistName: card.source.artist_name,
      cards: [card],
    });
  }

  return Array.from(groups.values());
}

export function formatWordLabel(card: Flashcard): string {
  const reading = card.reading?.trim();
  const readingPart = reading ? ` (${reading})` : "";

  return `${card.front_word}${readingPart} - ${card.meaning}`;
}

export function formatPhraseLabel(card: Flashcard): string {
  return `${card.front_word} - ${card.meaning}`;
}
