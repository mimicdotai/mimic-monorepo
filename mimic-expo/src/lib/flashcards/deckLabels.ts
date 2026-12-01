export type DeckKind = "vocabulary" | "phrases";

/** Deck titles in the language being studied, so each language's stack looks like its own. */
const DECK_LABELS: Record<string, Record<DeckKind, string>> = {
  ja: { vocabulary: "語彙", phrases: "歌詞" },
  it: { vocabulary: "Vocabolario", phrases: "Frasi" },
  fr: { vocabulary: "Vocabulaire", phrases: "Phrases" },
  no: { vocabulary: "Ordforråd", phrases: "Fraser" },
  ne: { vocabulary: "शब्दावली", phrases: "वाक्यांश" },
};

const ENGLISH: Record<DeckKind, string> = { vocabulary: "Vocabulary", phrases: "Phrases" };

export function deckLabel(language: string | null | undefined, kind: DeckKind): string {
  return DECK_LABELS[(language ?? "").toLowerCase()]?.[kind] ?? ENGLISH[kind];
}

/** The English name under the title, left out when the title already says the same. */
export function deckSubtitle(language: string | null | undefined, kind: DeckKind): string | null {
  return deckLabel(language, kind) === ENGLISH[kind] ? null : ENGLISH[kind];
}
