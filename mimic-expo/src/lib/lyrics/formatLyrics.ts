// Lyrics cached from the previous provider can still end with its licence notice.
const LEGACY_FOOTER_PATTERN =
  /\s*\*+ This Lyrics is NOT for Commercial use \*+[\s\S]*$/;

export function cleanLyricsBody(lyricsBody: string): string {
  return lyricsBody.replace(LEGACY_FOOTER_PATTERN, "").trim();
}

/**
 * Key used to match a lyric line to its translation: whitespace runs become one
 * space and the ends are trimmed. Must stay identical to lyric_line_key() in
 * backend/app/services/lyric_translation.py.
 */
export function lyricLineKey(line: string): string {
  return line.replace(/\s+/g, " ").trim();
}

export function splitLyricsStanzas(lyricsBody: string): string[] {
  const cleaned = cleanLyricsBody(lyricsBody);

  return cleaned
    .split(/\n\s*\n/)
    .map((stanza) => stanza.trim())
    .filter(Boolean);
}

export type LyricToken = {
  text: string;
  tappable: boolean;
};

const JAPANESE_CHAR_PATTERN =
  /[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF\u3400-\u4DBF]/;

const JAPANESE_SEGMENT_PATTERN =
  /[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF\u3400-\u4DBF]+|[^\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF\u3400-\u4DBF]+/g;

function isKanji(char: string): boolean {
  return /[\u4E00-\u9FAF\u3400-\u4DBF]/.test(char);
}

function isKana(char: string): boolean {
  return /[\u3040-\u309F\u30A0-\u30FF]/.test(char);
}

function splitJapaneseSegment(segment: string): string[] {
  if (!segment) {
    return [];
  }

  const parts: string[] = [];
  let current = "";
  let currentKind: "kanji" | "kana" | "other" = "other";

  for (const char of segment) {
    const kind = isKanji(char) ? "kanji" : isKana(char) ? "kana" : "other";

    if (current && kind !== currentKind && currentKind !== "other") {
      parts.push(current);
      current = "";
    }

    current += char;
    if (kind !== "other") {
      currentKind = kind;
    }
  }

  if (current) {
    parts.push(current);
  }

  return parts;
}

function splitLatinSegment(segment: string): string[] {
  return segment
    .split(/(\s+)/)
    .filter((part) => part.length > 0)
    .map((part) => part);
}

export function tokenizeLyricLine(line: string): LyricToken[] {
  const tokens: LyricToken[] = [];

  for (const segment of line.match(JAPANESE_SEGMENT_PATTERN) ?? [line]) {
    if (JAPANESE_CHAR_PATTERN.test(segment)) {
      for (const word of splitJapaneseSegment(segment)) {
        tokens.push({ text: word, tappable: true });
      }
      continue;
    }

    for (const part of splitLatinSegment(segment)) {
      tokens.push({
        text: part,
        tappable: part.trim().length > 0,
      });
    }
  }

  return tokens;
}

export type LyricsSelectionType = "word" | "verse";

export type LyricsSelection = {
  type: LyricsSelectionType;
  text: string;
  id: string;
  translation: string | null;
  description: string | null;
};

/** @deprecated Use LyricsSelection */
export type SelectedWord = LyricsSelection;

export function wordSelectionId(
  word: string,
  stanzaIndex: number,
  lineIndex: number,
  tokenIndex: number,
): string {
  return `word:${stanzaIndex}-${lineIndex}-${tokenIndex}:${word}`;
}

export function buildWordSelection(
  word: string,
  stanzaIndex: number,
  lineIndex: number,
  tokenIndex: number,
): LyricsSelection {
  return {
    type: "word",
    text: word,
    id: wordSelectionId(word, stanzaIndex, lineIndex, tokenIndex),
    translation: null,
    description: null,
  };
}

export function buildVerseSelection(
  verse: string,
  stanzaIndex: number,
  lineIndex: number,
): LyricsSelection {
  return {
    type: "verse",
    text: verse,
    id: `verse:${stanzaIndex}-${lineIndex}`,
    translation: null,
    description: null,
  };
}

/** @deprecated Use buildWordSelection */
export function buildWordDefinition(
  word: string,
  stanzaIndex = 0,
  lineIndex = 0,
  tokenIndex = 0,
): LyricsSelection {
  return buildWordSelection(word, stanzaIndex, lineIndex, tokenIndex);
}

/** Several neighbouring words of one line, saved as a phrase. */
export function buildRangeSelection(
  text: string,
  stanzaIndex: number,
  lineIndex: number,
  startToken: number,
  endToken: number,
): LyricsSelection {
  return {
    type: "verse",
    text,
    id: `range:${stanzaIndex}-${lineIndex}:${startToken}-${endToken}`,
    translation: null,
    description: null,
  };
}

export function verseSelectionId(
  stanzaIndex: number,
  lineIndex: number,
): string {
  return `verse:${stanzaIndex}-${lineIndex}`;
}

export function getContextLineFromSelection(
  selection: LyricsSelection,
  stanzas: string[],
): string {
  const verseMatch = selection.id.match(/^verse:(\d+)-(\d+)$/);
  if (verseMatch) {
    const stanzaIndex = Number(verseMatch[1]);
    const lineIndex = Number(verseMatch[2]);
    return stanzas[stanzaIndex]?.split("\n")[lineIndex] ?? selection.text;
  }

  const wordMatch = selection.id.match(/^(?:word|range):(\d+)-(\d+)[-:]/);
  if (wordMatch) {
    const stanzaIndex = Number(wordMatch[1]);
    const lineIndex = Number(wordMatch[2]);
    return stanzas[stanzaIndex]?.split("\n")[lineIndex] ?? selection.text;
  }

  return selection.text;
}
