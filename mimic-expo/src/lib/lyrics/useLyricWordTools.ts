import { useEffect, useMemo, useState } from "react";

import {
  fetchLyricsRomanization,
  fetchLyricsTokens,
  matchWord,
  type LyricWordToken,
  type TextRange,
  type WordMatch,
} from "../api/lyrics";
import {
  lyricLineKey,
  tokenizeLyricLine,
  verseSelectionId,
  type LyricsSelection,
} from "./formatLyrics";
import { hasRomanization, hasServerWords } from "./serverWords";

type LineTokens = ReadonlyMap<string, LyricWordToken[]>;

// Word splits never change for a track, so they are kept for the app session.
const tokenCache = new Map<string, LineTokens>();
const romanizationCache = new Map<string, ReadonlyMap<string, string>>();

// How long to wait before asking again after a failed request, per retry.
const RETRY_DELAYS_MS = [2000, 5000, 10000, 20000];

// Looking the same word up again costs a dictionary and a translator request each time.
const matchCache = new Map<string, WordMatch>();
const MATCH_CACHE_LIMIT = 300;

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
  /** Where the selection sits in the line's romanisation, with the romanisation it counts in. */
  romanization?: { line: string; ranges: TextRange[] } | null;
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
 * selected word or phrase its meaning and where the line's translation says it.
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

  const [romanizations, setRomanizations] = useState<ReadonlyMap<string, string> | null>(
    spotifyTrackId ? (romanizationCache.get(spotifyTrackId) ?? null) : null,
  );
  useEffect(() => {
    if (!spotifyTrackId || !hasLyrics || !hasRomanization(normalizedLanguage)) {
      setRomanizations(null);
      return;
    }
    const cached = romanizationCache.get(spotifyTrackId);
    if (cached) {
      setRomanizations(cached);
      return;
    }
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let tries = 0;
    const ask = () => {
      tries += 1;
      fetchLyricsRomanization(spotifyTrackId)
        .then((response) => {
          const map = new Map<string, string>();
          for (const line of response.lines) {
            map.set(line.source, line.text);
          }
          romanizationCache.set(spotifyTrackId, map);
          if (!cancelled) {
            setRomanizations(map);
          }
        })
        .catch(() => {
          // The lyrics are shown without it meanwhile; a failed request is asked again.
          if (!cancelled && tries < RETRY_DELAYS_MS.length + 1) {
            timer = setTimeout(ask, RETRY_DELAYS_MS[tries - 1]);
          }
        });
    };
    ask();
    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [spotifyTrackId, hasLyrics, normalizedLanguage]);

  useEffect(() => {
    if (!spotifyTrackId || !hasLyrics || !hasServerWords(normalizedLanguage)) {
      setLineTokens(null);
      return;
    }
    const cached = tokenCache.get(spotifyTrackId);
    if (cached) {
      setLineTokens(cached);
      return;
    }

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let tries = 0;
    const ask = () => {
      tries += 1;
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
          // The lyrics still work with the built-in word splitting, but without the word
          // colours, so a failed request (a slow or restarting server) is asked again.
          if (!cancelled && tries < RETRY_DELAYS_MS.length + 1) {
            timer = setTimeout(ask, RETRY_DELAYS_MS[tries - 1]);
          }
        });
    };
    ask();
    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [spotifyTrackId, hasLyrics, normalizedLanguage]);

  // Which line and words the selection covers, read back from its id.
  const selected = useMemo(() => {
    if (!selection) {
      return null;
    }
    const word = selection.id.match(/^word:(\d+)-(\d+)-(\d+):/);
    const parts = word ?? selection.id.match(/^range:(\d+)-(\d+):(\d+)-(\d+)$/);
    if (!parts) {
      return null;
    }
    const stanzaIndex = Number(parts[1]);
    const lineIndex = Number(parts[2]);
    const firstToken = Number(parts[3]);
    const line = stanzas[stanzaIndex]?.split("\n")[lineIndex];
    if (line === undefined) {
      return null;
    }
    const key = lyricLineKey(line);
    const serverTokens = lineTokens?.get(key);
    // The same split the lyrics are drawn with.
    const tokens: { text: string }[] = serverTokens ?? tokenizeLyricLine(line);
    const token = word ? serverTokens?.[firstToken] : undefined;
    return {
      id: selection.id,
      word: selection.text,
      kind: word ? ("word" as const) : ("phrase" as const),
      lineId: verseSelectionId(stanzaIndex, lineIndex),
      lineKey: key,
      line: key,
      // What comes before it in the line tells a repeated word apart.
      prefix: tokens
        .slice(0, firstToken)
        .map((item) => item.text)
        .join(""),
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

    const request = {
      language: normalizedLanguage,
      word: selected.word,
      line: selected.line,
      prefix: selected.prefix,
      kind: selected.kind,
      ...(selected.baseForm ? { base_form: selected.baseForm } : {}),
      // Particles and endings have no word of their own to point at.
      ...(lineTranslation && selected.isContent ? { translation: lineTranslation } : {}),
    };
    const cacheKey = JSON.stringify(request);
    const remembered = matchCache.get(cacheKey);
    if (remembered) {
      setMatch({ id: selected.id, result: remembered });
      return;
    }

    let cancelled = false;
    setMatch({ id: selected.id, result: null });
    matchWord(request)
      .then((result) => {
        if (request.kind === "phrase" && result.kind !== "phrase") {
          // An older server read the phrase as one word; its answer would mislead.
          if (!cancelled) {
            setMatch(null);
          }
          return;
        }
        // An answer without a place in the translation may just have been a slow service,
        // so it is asked again next time.
        if (result.highlights.length > 0 || !request.translation) {
          if (matchCache.size >= MATCH_CACHE_LIMIT) {
            matchCache.clear();
          }
          matchCache.set(cacheKey, result);
        }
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

  const romanRanges = current?.result?.romanization_highlights ?? [];
  const romanLine = current?.result?.romanization_line ?? null;
  const highlight: TranslationHighlight | null =
    current?.result && selected && (current.result.highlights.length > 0 || romanRanges.length > 0)
      ? {
          lineId: selected.lineId,
          ranges: current.result.highlights,
          romanization: romanLine && romanRanges.length > 0 ? { line: romanLine, ranges: romanRanges } : null,
        }
      : null;

  return {
    lineTokens,
    wordInfo,
    highlight,
    romanizations,
    /** The picked word's dictionary form, where the lyrics give one. */
    selectedBaseForm: selected?.baseForm,
  };
}
