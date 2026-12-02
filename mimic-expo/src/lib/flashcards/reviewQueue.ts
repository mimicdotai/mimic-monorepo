import type { ReviewQueueCard, ReviewRating } from "../api/flashcards";

export type LocalReviewCard = ReviewQueueCard & {
  availableAt?: number;
};

export function filterAvailableCards(queue: LocalReviewCard[]): LocalReviewCard[] {
  const now = Date.now();
  return queue.filter((card) => !card.availableAt || card.availableAt <= now);
}

/**
 * The cards to study now. Cards waiting out a learning step are held back while others are
 * ready; when only those are left, the one due soonest is shown early, so a session never
 * ends with cards still waiting to come back.
 */
export function readyCards(queue: LocalReviewCard[]): LocalReviewCard[] {
  const ready = filterAvailableCards(queue);
  if (ready.length > 0 || queue.length === 0) {
    return ready;
  }
  const soonest = queue.reduce((first, card) =>
    (card.availableAt ?? 0) < (first.availableAt ?? 0) ? card : first,
  );
  return [soonest];
}

export function removeCurrentCard(queue: LocalReviewCard[]): LocalReviewCard[] {
  return queue.slice(1);
}

export function scheduleAgainReinsert(
  card: ReviewQueueCard,
  delayMs = 60_000,
): LocalReviewCard {
  return {
    ...card,
    availableAt: Date.now() + delayMs,
  };
}

export function shouldReinsertOnRating(rating: ReviewRating): boolean {
  return rating === "again";
}

export function formatRatingLabel(rating: ReviewRating): string {
  return rating.charAt(0).toUpperCase() + rating.slice(1);
}

export function getDeckEmptyMessage(deck: {
  total: number;
  due_today: number;
  remaining_today: number;
  reviewed_today: number;
}): { title: string; subtitle: string } {
  if (deck.total === 0) {
    return {
      title: "No cards yet",
      subtitle: "Create flashcards from a song's lyrics to start studying.",
    };
  }

  if (deck.due_today === 0) {
    return {
      title: "You're done for today!",
      subtitle: "Nothing is scheduled for this deck right now. Check back tomorrow.",
    };
  }

  if (deck.remaining_today === 0) {
    return {
      title: "All due cards reviewed",
      subtitle: "Great work — you've finished today's reviews for this deck.",
    };
  }

  return {
    title: `${deck.remaining_today} left today`,
    subtitle: "Tap Start review when you're ready.",
  };
}
