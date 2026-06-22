export type FlashcardDeckStats = {
  total: number;
  inProgress: number;
  completed: number;
};

export type FlashcardTabStats = {
  vocabulary: FlashcardDeckStats;
  phrases: FlashcardDeckStats;
};

const defaultDeckStats: FlashcardDeckStats = {
  total: 0,
  inProgress: 0,
  completed: 0,
};

let stats: FlashcardTabStats = {
  vocabulary: { ...defaultDeckStats },
  phrases: { ...defaultDeckStats },
};

const listeners = new Set<() => void>();

export function getFlashcardTabStats(): FlashcardTabStats {
  return stats;
}

export function getWordFlashcardStats(): FlashcardDeckStats {
  return stats.vocabulary;
}

export function getPhraseFlashcardStats(): FlashcardDeckStats {
  return stats.phrases;
}

export function setVocabularyFlashcardStats(next: FlashcardDeckStats): void {
  stats = { ...stats, vocabulary: next };
  listeners.forEach((listener) => listener());
}

export function setPhraseFlashcardStats(next: FlashcardDeckStats): void {
  stats = { ...stats, phrases: next };
  listeners.forEach((listener) => listener());
}

export function subscribeFlashcardTabStats(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const subscribeWordFlashcardStats = subscribeFlashcardTabStats;

export function setWordFlashcardStats(next: FlashcardDeckStats): void {
  setVocabularyFlashcardStats(next);
}
