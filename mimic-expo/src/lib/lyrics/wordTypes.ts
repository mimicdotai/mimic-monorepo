import { useEffect, useState } from "react";

import { fetchLyricsWordTypes } from "../api/lyrics";

/** The word classes the lyrics can be coloured by, with the colour and name of each. */
export const WORD_TYPES = {
  noun: { label: "Noun", color: "#6fb1ff" },
  verb: { label: "Verb", color: "#ff8a80" },
  adjective: { label: "Adjective", color: "#ffd166" },
  adverb: { label: "Adverb", color: "#c792ea" },
  pronoun: { label: "Pronoun", color: "#7fdbca" },
  // Small grammar words get a colour of their own: grey read as "not coloured".
  particle: { label: "Particle", color: "#b8e986" },
  // Prepositions, articles and conjunctions in the languages that have them.
  function: { label: "Linking word", color: "#b8e986" },
} as const;

export type WordType = keyof typeof WORD_TYPES;

/** The legend for Japanese, and for the languages whose small words are linking words. */
export const JAPANESE_WORD_TYPES: WordType[] = ["noun", "verb", "adjective", "adverb", "pronoun", "particle"];
export const SPACED_WORD_TYPES: WordType[] = ["noun", "verb", "adjective", "adverb", "pronoun", "function"];

/** The colour for a word of this class; undefined for classes that keep the normal colour. */
export function wordTypeColor(kind: string | null | undefined): string | undefined {
  return kind && kind in WORD_TYPES ? WORD_TYPES[kind as WordType].color : undefined;
}

/** How easy a word is to look up, with the colour and name of each rating. */
export const WORD_EASE = {
  clear: { label: "Clear meaning", color: "#1DB954" },
  several: { label: "Several meanings", color: "#ffd166" },
  unknown: { label: "Not in the dictionary", color: "#ff6b6b" },
} as const;

export type WordEase = keyof typeof WORD_EASE;
export const WORD_EASE_ORDER: WordEase[] = ["clear", "several", "unknown"];

/** The colour for a word with this rating; undefined while the word is not rated yet. */
export function wordEaseColor(ease: string | null | undefined): string | undefined {
  return ease && ease in WORD_EASE ? WORD_EASE[ease as WordEase].color : undefined;
}

/** A lyric word as the server keys it: lower-cased, without the punctuation around it. */
export function wordTypeKey(token: string): string {
  return token.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "").toLowerCase();
}

export type WordKinds = ReadonlyMap<string, string>;
export type WordInfo = { kinds: WordKinds | null; ease: WordKinds | null };

const POLL_MS = 5000;
const MAX_POLLS = 24;
const kindsCache = new Map<string, WordKinds>();
const easeCache = new Map<string, WordKinds>();

/**
 * Word classes for a song in a language that is split on spaces. The server looks new words
 * up in the background, so this asks again every few seconds until none are pending.
 * Comes with each word's ease rating, from the same answer. Japanese words carry their
 * class already, so for Japanese only the ratings arrive, keyed by dictionary form.
 */
export function useLyricWordInfo(spotifyTrackId: string | undefined, enabled: boolean): WordInfo {
  const [kinds, setKinds] = useState<WordKinds | null>(
    spotifyTrackId ? (kindsCache.get(spotifyTrackId) ?? null) : null,
  );
  const [ease, setEase] = useState<WordKinds | null>(
    spotifyTrackId ? (easeCache.get(spotifyTrackId) ?? null) : null,
  );

  useEffect(() => {
    if (!spotifyTrackId || !enabled) {
      return;
    }
    const cached = kindsCache.get(spotifyTrackId);
    const cachedEase = easeCache.get(spotifyTrackId);
    setKinds(cached ?? null);
    setEase(cachedEase ?? null);
    if (cached || cachedEase) {
      return;
    }
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let polls = 0;

    const ask = async () => {
      try {
        const answer = await fetchLyricsWordTypes(spotifyTrackId);
        if (cancelled) {
          return;
        }
        const map: WordKinds = new Map(Object.entries(answer.kinds));
        if (map.size > 0) {
          setKinds(map);
        }
        const easeMap: WordKinds = new Map(Object.entries(answer.ease ?? {}));
        if (easeMap.size > 0) {
          setEase(easeMap);
        }
        polls += 1;
        if (answer.pending > 0 && polls < MAX_POLLS) {
          timer = setTimeout(ask, POLL_MS);
        } else {
          // Japanese gets ratings only, so either one being known is worth keeping.
          if (map.size > 0) {
            kindsCache.set(spotifyTrackId, map);
          }
          if (easeMap.size > 0) {
            easeCache.set(spotifyTrackId, easeMap);
          }
        }
      } catch {
        // The lyrics work without colours, but a failed request (a slow or restarting
        // server) is asked again a few times rather than leaving them off.
        polls += 1;
        if (!cancelled && polls < MAX_POLLS) {
          timer = setTimeout(ask, POLL_MS);
        }
      }
    };
    void ask();

    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [enabled, spotifyTrackId]);

  return { kinds, ease };
}
