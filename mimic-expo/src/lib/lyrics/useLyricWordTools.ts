import { useEffect, useMemo, useState } from "react";

import {
  fetchLyricsTokens,
  matchWord,
  type LyricWordToken,
  type TextRange,
  type WordMatch,
} from "../api/lyrics";
import {
  lyricLineKey,
  verseSelectionId,
  type LyricsSelection,
} from "./formatLyrics";

type LineTokens = ReadonlyMap<string, LyricWordToken[]>;

// Word splits never change for a track, so they are kept for the app session.
const tokenCache = new Map<string, LineTokens>();

export type SelectedWordInfo = {
  selectionId: string;
  isLoading: boolean;
  reading: string | null;
  meaning: string | null;
  dictionaryForm: string | null;
};

export type TranslationHighlight = {
  /** The line it belongs to, as a verse selection id. */
  lineId: string;
  ranges: TextRange[];
};

type Options = {
  spotifyTrackId: string | undefined;
  stanzas: string[];
  language: string | null | undefined;
  selection: LyricsSelection | null;
  translations: ReadonlyMap<string, string> | null;
};

/**
 * Word-level help for the lyrics view: real word boundaries for Japanese, and for the
 * selected word its meaning and where it appears in the line's translation.
 */
export function useLyricWordTools({
  spotifyTrackId,
  stanzas,
  language,
  selection,
  translations,
}: Options) {
  const [lineTokens, setLineTokens] = useState<LineTokens | null>(
    spotifyTrackId ? (tokenCache.get(spotifyTrackId) ?? null) : null,
  );
  const [match, setMatch] = useState<{ id: string; result: WordMatch | null } | null>(
    null,
  );

  const normalizedLanguage = (language ?? "").trim().toLowerCase();
  const hasLyrics = stanzas.length > 0;

  useEffect(() => {
    if (!spotifyTrackId || !hasLyrics || normalizedLanguage !== "ja") {
      setLineTokens(null);
      return;
    }
    const cached = tokenCache.get(spotifyTrackId);
    if (cached) {
      setLineTokens(cached);
      return;
    }

    let cancelled = false;
    fetchLyricsTokens(spotifyTrackId)
      .then((response) => {
        const map = new Map<string, LyricWordToken[]>();
        for (const line of response.lines) {
          map.set(line.source, line.tokens);
        }
        tokenCache.set(spotifyTrackId, map);
        if (!cancelled) {
          setLineTokens(map);
        }
      })
      .catch(() => {
        // The lyrics still work with the built-in word splitting.
      });
    return () => {
      cancelled = true;
    };
  }, [spotifyTrackId, hasLyrics, normalizedLanguage]);

  // Which line and token the selected word is, read back from its id.
  const selected = useMemo(() => {
    if (!selection || selection.type !== "word") {
      return null;
    }
    const parts = selection.id.match(/^word:(\d+)-(\d+)-(\d+):/);
    if (!parts) {
      return null;
    }
    const stanzaIndex = Number(parts[1]);
    const lineIndex = Number(parts[2]);
    const tokenIndex = Number(parts[3]);
    const line = stanzas[stanzaIndex]?.split("\n")[lineIndex];
    if (line === undefined) {
      return null;
    }
    const key = lyricLineKey(line);
    const token = lineTokens?.get(key)?.[tokenIndex];
    return {
      id: selection.id,
      word: selection.text,
      lineId: verseSelectionId(stanzaIndex, lineIndex),
      lineKey: key,
      line: key,
      baseForm: token && token.text === selection.text ? token.base : undefined,
      isContent: token ? token.content : true,
    };
  }, [selection, stanzas, lineTokens]);

  const lineTranslation = selected ? (translations?.get(selected.lineKey) ?? null) : null;

  useEffect(() => {
    if (!selected || !normalizedLanguage || normalizedLanguage === "und") {
      setMatch(null);
      return;
    }

    let cancelled = false;
    setMatch({ id: selected.id, result: null });
    matchWord({
      language: normalizedLanguage,
      word: selected.word,
      line: selected.line,
      ...(selected.baseForm ? { base_form: selected.baseForm } : {}),
      // Particles and endings have no word of their own to point at.
      ...(lineTranslation && selected.isContent ? { translation: lineTranslation } : {}),
    })
      .then((result) => {
        if (!cancelled) {
          setMatch({ id: selected.id, result });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setMatch(null);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selected, lineTranslation, normalizedLanguage]);

  const current = match && selected && match.id === selected.id ? match : null;

  const wordInfo: SelectedWordInfo | null = current
    ? {
        selectionId: current.id,
        isLoading: current.result === null,
        reading: current.result?.reading ?? null,
        meaning: current.result?.meaning ?? null,
        dictionaryForm: current.result?.dictionary_form ?? null,
      }
    : null;

  const highlight: TranslationHighlight | null =
    current?.result && selected && current.result.highlights.length > 0
      ? { lineId: selected.lineId, ranges: current.result.highlights }
      : null;

  return { lineTokens, wordInfo, highlight };
}
