import { usableListenLines, type TimedLine } from "./listenRound";

/** A word of a line that can be left out, with where it sits in the line. */
export type FillWord = { text: string; start: number; end: number };

export type FillRound = {
  /** The whole line, shown once the answer is given. */
  text: string;
  startMs: number;
  endMs: number | null;
  /** The line around the missing word. */
  before: string;
  after: string;
  answer: string;
  /** Four words of the same song, one of them the missing word. */
  options: string[];
  correctIndex: number;
};

export const FILL_OPTIONS = 4;
const MIN_WORD_LENGTH = 3;

const fold = (text: string) => text.trim().toLowerCase();

function shuffled<T>(items: T[], random: () => number): T[] {
  const copy = [...items];
  for (let index = copy.length - 1; index > 0; index -= 1) {
    const other = Math.floor(random() * (index + 1));
    [copy[index], copy[other]] = [copy[other], copy[index]];
  }
  return copy;
}

/** The words of a line written with spaces: runs of letters, three letters or more. */
export function spacedWords(line: string): FillWord[] {
  const words: FillWord[] = [];
  for (const match of line.matchAll(/[\p{L}\p{M}]+(?:['’-][\p{L}\p{M}]+)*/gu)) {
    if ([...match[0]].length >= MIN_WORD_LENGTH) {
      words.push({ text: match[0], start: match.index, end: match.index + match[0].length });
    }
  }
  return words;
}

/**
 * The words of a line that the server has split (Japanese): each given word is found in
 * the line in order. Words that are not found are skipped.
 */
export function splitWords(line: string, words: string[]): FillWord[] {
  const found: FillWord[] = [];
  let from = 0;
  for (const word of words) {
    const start = word ? line.indexOf(word, from) : -1;
    if (start >= 0) {
      found.push({ text: word, start, end: start + word.length });
      from = start + word.length;
    }
  }
  return found;
}

/**
 * Up to ``count`` rounds from one song. Each plays a line with one word left out; the
 * wrong answers are other words of the same song. Empty when the song has too few words.
 */
export function buildFillRounds(
  lines: TimedLine[],
  count: number,
  wordsOf: (line: string) => FillWord[] = spacedWords,
  random: () => number = Math.random,
): FillRound[] {
  const usable = usableListenLines(lines);
  const perLine = usable.map((line) => ({ line, words: wordsOf(line.text) }));
  const vocabulary = new Map<string, string>();
  for (const { words } of perLine) {
    for (const word of words) {
      if (!vocabulary.has(fold(word.text))) {
        vocabulary.set(fold(word.text), word.text);
      }
    }
  }
  if (vocabulary.size < FILL_OPTIONS) {
    return [];
  }
  const starts = [...new Set(lines.map((line) => line.start_ms))].sort((a, b) => a - b);
  const rounds: FillRound[] = [];
  for (const { line, words } of shuffled(perLine, random)) {
    if (rounds.length >= count) {
      break;
    }
    // A line needs something left to read once a word is taken out.
    if (words.length < 2) {
      continue;
    }
    const missing = shuffled(words, random)[0];
    const inLine = new Set(words.map((word) => fold(word.text)));
    const decoys = shuffled(
      [...vocabulary.entries()].filter(([key]) => !inLine.has(key)).map(([, text]) => text),
      random,
    ).slice(0, FILL_OPTIONS - 1);
    if (decoys.length < FILL_OPTIONS - 1) {
      continue;
    }
    const options = shuffled([missing.text, ...decoys], random);
    rounds.push({
      text: line.text,
      startMs: line.start_ms,
      endMs: starts.find((start) => start > line.start_ms) ?? null,
      before: line.text.slice(0, missing.start),
      after: line.text.slice(missing.end),
      answer: missing.text,
      options,
      correctIndex: options.indexOf(missing.text),
    });
  }
  return rounds;
}
