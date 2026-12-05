/** A lyric line with the moment it is sung. */
export type TimedLine = { text: string; start_ms: number };

export type ListenRound = {
  /** The line that is played. */
  text: string;
  startMs: number;
  /** When the line ends: the start of whatever is sung next, if anything. */
  endMs: number | null;
  /** Four lines of the same song, one of them the line that is played. */
  options: string[];
  correctIndex: number;
};

export const LISTEN_OPTIONS = 4;
const MIN_LINE_LENGTH = 6;

const fold = (text: string) => text.trim().toLowerCase().replace(/\s+/g, " ");

function shuffled<T>(items: T[], random: () => number): T[] {
  const copy = [...items];
  for (let index = copy.length - 1; index > 0; index -= 1) {
    const other = Math.floor(random() * (index + 1));
    [copy[index], copy[other]] = [copy[other], copy[index]];
  }
  return copy;
}

/**
 * Lines a round can be built from: long enough to tell apart, and each text once (a chorus
 * that repeats is kept at its first moment).
 */
export function usableListenLines(lines: TimedLine[]): TimedLine[] {
  const seen = new Set<string>();
  return lines.filter((line) => {
    const key = fold(line.text);
    if (key.length < MIN_LINE_LENGTH || seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
}

export function canPlayListen(lines: TimedLine[]): boolean {
  return usableListenLines(lines).length >= LISTEN_OPTIONS;
}

/** Up to ``count`` rounds from one song, each with three other lines of it as wrong answers. */
export function buildListenRounds(
  lines: TimedLine[],
  count: number,
  random: () => number = Math.random,
): ListenRound[] {
  const usable = usableListenLines(lines);
  if (usable.length < LISTEN_OPTIONS) {
    return [];
  }
  const starts = [...new Set(lines.map((line) => line.start_ms))].sort((a, b) => a - b);
  return shuffled(usable, random)
    .slice(0, count)
    .map((line) => {
      const decoys = shuffled(
        usable.filter((other) => other !== line),
        random,
      ).slice(0, LISTEN_OPTIONS - 1);
      const options = shuffled([line, ...decoys], random).map((option) => option.text);
      return {
        text: line.text,
        startMs: line.start_ms,
        endMs: starts.find((start) => start > line.start_ms) ?? null,
        options,
        correctIndex: options.indexOf(line.text),
      };
    });
}
