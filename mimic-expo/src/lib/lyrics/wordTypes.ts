/** The word classes the lyrics can be coloured by, with the colour and name of each. */
export const WORD_TYPES = {
  noun: { label: "Noun", color: "#6fb1ff" },
  verb: { label: "Verb", color: "#ff8a80" },
  adjective: { label: "Adjective", color: "#ffd166" },
  adverb: { label: "Adverb", color: "#c792ea" },
  pronoun: { label: "Pronoun", color: "#7fdbca" },
  particle: { label: "Particle", color: "#8a8a8a" },
} as const;

export type WordType = keyof typeof WORD_TYPES;

/** The colour for a word of this class; undefined for classes that keep the normal colour. */
export function wordTypeColor(kind: string | null | undefined): string | undefined {
  return kind && kind in WORD_TYPES ? WORD_TYPES[kind as WordType].color : undefined;
}
