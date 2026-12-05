/** One question of the speed round: a word and a meaning that is or is not its own. */
export type SpeedCard = { id: string; front_word: string; reading: string | null; meaning: string };

export type SpeedQuestion = {
  card: SpeedCard;
  shownMeaning: string;
  /** Whether the shown meaning really belongs to the word. */
  isCorrect: boolean;
};

export const SPEED_MIN_CARDS = 4;

const fold = (text: string) => text.trim().toLowerCase();

/** Cards the game can use: one per word, each with a meaning. */
export function usableSpeedCards<T extends SpeedCard>(cards: T[]): T[] {
  const seen = new Set<string>();
  return cards.filter((card) => {
    const key = fold(card.front_word);
    if (!key || !card.meaning.trim() || seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
}

/** Whether there are enough different meanings for a wrong one to be offered. */
export function canPlaySpeedRound(cards: SpeedCard[]): boolean {
  const usable = usableSpeedCards(cards);
  return usable.length >= SPEED_MIN_CARDS && new Set(usable.map((card) => fold(card.meaning))).size >= 2;
}

/**
 * The next question: a card other than the previous one, shown half the time with its own
 * meaning and half the time with another card's.
 */
export function nextSpeedQuestion(
  cards: SpeedCard[],
  previousId: string | null,
  random: () => number = Math.random,
): SpeedQuestion {
  const pool = cards.length > 1 ? cards.filter((card) => card.id !== previousId) : cards;
  const card = pool[Math.floor(random() * pool.length)];
  const others = cards.filter((other) => fold(other.meaning) !== fold(card.meaning));
  if (random() < 0.5 || others.length === 0) {
    return { card, shownMeaning: card.meaning, isCorrect: true };
  }
  const decoy = others[Math.floor(random() * others.length)];
  return { card, shownMeaning: decoy.meaning, isCorrect: false };
}
