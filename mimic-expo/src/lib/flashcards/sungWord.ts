/**
 * Where a card's word stands in its lyric line, for languages that write an ending onto
 * the word (Korean 낭만 + 을, Turkish ev + de). The card is titled with the word alone, so
 * the line shows which part is the word and which the ending.
 */

// The particles a Korean word can be sung with.
export const KOREAN_PARTICLES = [
  "에서는", "에게서", "으로는", "이라고", "에서", "에게", "한테", "으로", "이랑", "처럼", "까지", "부터",
  "보다", "마다", "라고", "은", "는", "이", "가", "을", "를", "의", "에", "도", "로", "와", "과", "만", "랑", "야",
];

const ENDING_LANGUAGES = new Set(["ko", "ne", "tr", "fi"]);
const LONGEST_ENDING = 8;
const LEADING = /^[\s.,;:!?…"'“”‘’([~\-、。！？]+/;
const EDGE = /^[\s.,;:!?…"'“”‘’()[\]~\-、。！？]+|[\s.,;:!?…"'“”‘’()[\]~\-、。！？]+$/g;

export type SungWord = {
  before: string;
  word: string;
  /** What is written onto the word in this line; empty when it is sung bare. */
  ending: string;
  after: string;
};

export function findSungWord(line: string, front: string, language: string): SungWord | null {
  const word = front.trim();
  if (!ENDING_LANGUAGES.has(language) || !word || /\s/.test(word)) {
    return null;
  }
  const wanted = word.toLowerCase();
  let withEnding: SungWord | null = null;
  let offset = 0;
  for (const part of line.split(/(\s+)/)) {
    const start = offset;
    offset += part.length;
    const lead = part.length - part.replace(LEADING, "").length;
    const core = part.replace(EDGE, "");
    if (!core.toLowerCase().startsWith(wanted)) {
      continue;
    }
    const ending = core.slice(word.length);
    // 나라 is no 나 + 라: a Korean ending has to be a particle.
    if (language === "ko" ? ending && !KOREAN_PARTICLES.includes(ending) : ending.length > LONGEST_ENDING) {
      continue;
    }
    const wordStart = start + lead;
    const found = {
      before: line.slice(0, wordStart),
      word: line.slice(wordStart, wordStart + word.length),
      ending,
      after: line.slice(wordStart + core.length),
    };
    if (!ending) {
      return found; // sung bare somewhere in the line: that is the word
    }
    withEnding ??= found;
  }
  return withEnding;
}

const LINE_NOTE_LABEL = "In this line: ";

/** The "meaning in this line" note out of a card's notes, when it has one. */
export function lineNote(notes: string | null | undefined): string | null {
  const found = (notes ?? "").split("\n").find((line) => line.startsWith(LINE_NOTE_LABEL));
  return found ? found.slice(LINE_NOTE_LABEL.length).trim() || null : null;
}
