import { useMemo, useSyncExternalStore } from "react";

import { ApiError } from "../api/client";
import { setFlashcardKnown } from "../api/flashcards";

type CardMark = { id: string; is_suspended: boolean };

/**
 * What this run of the app changed, by card. A list on screen can be older than a change made
 * from another screen, so the change is kept here and read over the list's own answer.
 */
let changed: ReadonlyMap<string, boolean> = new Map();
const listeners = new Set<() => void>();

function remember(cardId: string, known: boolean): void {
  const next = new Map(changed);
  next.set(cardId, known);
  changed = next;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const current = () => changed;

/**
 * Whether a card is marked "I know it": it is kept out of reviews (the server calls that
 * suspended) and its word still counts as one the learner knows.
 */
export function isCardKnown(card: CardMark): boolean {
  return changed.get(card.id) ?? card.is_suspended;
}

/** The same for something on screen: it is drawn again when the card's mark changes. */
export function useCardKnown(card: CardMark | null | undefined): boolean {
  const changes = useSyncExternalStore(subscribe, current, current);
  return card ? (changes.get(card.id) ?? card.is_suspended) : false;
}

/** The cards still being studied. Worked out again when any card's mark changes. */
export function useStudiedCards<Card extends CardMark>(cards: Card[]): Card[] {
  const changes = useSyncExternalStore(subscribe, current, current);
  return useMemo(
    () => cards.filter((card) => !(changes.get(card.id) ?? card.is_suspended)),
    [cards, changes],
  );
}

/** Marks a saved card as known, or brings it back into the reviews. */
export async function setCardKnown(cardId: string, known: boolean): Promise<void> {
  await setFlashcardKnown(cardId, known);
  remember(cardId, known);
}

/** Whether marking failed because the card itself is gone (deleted from another phone). */
export function cardIsGone(error: unknown): boolean {
  return (
    error instanceof ApiError && error.status === 404 && error.message === "Flashcard not found"
  );
}

/** The card was saved from its own page with this setting. */
export function rememberCardKnown(cardId: string, known: boolean): void {
  remember(cardId, known);
}
