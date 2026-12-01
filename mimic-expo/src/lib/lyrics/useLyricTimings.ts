import { useCallback, useEffect, useState } from "react";

import { fetchLyricsTimings } from "../api/lyrics";
import { lyricLineKey, type LyricsSelection } from "./formatLyrics";

/** Line text -> every moment (ms) it is sung, in song order. */
type Timings = ReadonlyMap<string, number[]>;

const timingsCache = new Map<string, Timings>();

function selectionLineIndex(selection: LyricsSelection): [number, number] | null {
  const match = selection.id.match(/^(?:verse|word):(\d+)-(\d+)/);
  return match ? [Number(match[1]), Number(match[2])] : null;
}

/** Looks up when a selected word or line is sung, so it can link to that moment of the song. */
export function useLyricTimings(spotifyTrackId: string | undefined, stanzas: string[]) {
  const [timings, setTimings] = useState<Timings | null>(
    spotifyTrackId ? (timingsCache.get(spotifyTrackId) ?? null) : null,
  );

  useEffect(() => {
    if (!spotifyTrackId || stanzas.length === 0 || timingsCache.has(spotifyTrackId)) {
      return;
    }
    let cancelled = false;

    fetchLyricsTimings(spotifyTrackId)
      .then((data) => {
        const map = new Map<string, number[]>();
        for (const line of data.lines) {
          const key = lyricLineKey(line.text);
          map.set(key, [...(map.get(key) ?? []), line.start_ms]);
        }
        timingsCache.set(spotifyTrackId, map);
        if (!cancelled) {
          setTimings(map);
        }
      })
      .catch(() => {
        // No timings just means no "play from here" link.
      });

    return () => {
      cancelled = true;
    };
  }, [spotifyTrackId, stanzas.length]);

  const startMsFor = useCallback(
    (selection: LyricsSelection | null): number | null => {
      const index = selection ? selectionLineIndex(selection) : null;
      if (!timings || !index) {
        return null;
      }
      const [stanzaIndex, lineIndex] = index;
      const lines = stanzas.map((stanza) => stanza.split("\n"));
      const line = lines[stanzaIndex]?.[lineIndex];
      if (line === undefined) {
        return null;
      }
      const key = lyricLineKey(line);
      const moments = timings.get(key);
      if (!moments?.length) {
        return null;
      }
      // A repeated line (a chorus) links to the matching repeat, not always the first.
      let earlier = 0;
      for (let s = 0; s <= stanzaIndex; s += 1) {
        const end = s === stanzaIndex ? lineIndex : lines[s].length;
        for (let l = 0; l < end; l += 1) {
          if (lyricLineKey(lines[s][l]) === key) {
            earlier += 1;
          }
        }
      }
      return moments[Math.min(earlier, moments.length - 1)];
    },
    [stanzas, timings],
  );

  return { startMsFor };
}
