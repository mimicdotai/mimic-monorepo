import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchLyricsTimings } from "../api/lyrics";
import { canPlayInSong, useMusicService } from "../music/service";
import { lyricLineKey, verseSelectionId, type LyricsSelection } from "./formatLyrics";

/** Line text -> every moment (ms) it is sung, in song order. */
type Timings = ReadonlyMap<string, number[]>;

const timingsCache = new Map<string, Timings>();

/** Fetches (once per track) when each line is sung. */
export async function loadLyricTimings(spotifyTrackId: string): Promise<Timings> {
  const cached = timingsCache.get(spotifyTrackId);
  if (cached) {
    return cached;
  }
  const data = await fetchLyricsTimings(spotifyTrackId);
  const map = new Map<string, number[]>();
  for (const line of data.lines) {
    const key = lyricLineKey(line.text);
    map.set(key, [...(map.get(key) ?? []), line.start_ms]);
  }
  timingsCache.set(spotifyTrackId, map);
  return map;
}

type CardMomentSource = {
  spotifyTrackId: string | null | undefined;
  exampleLyric: string | null | undefined;
  savedStartMs: number | null | undefined;
};

/**
 * The moment (ms) a card's lyric line is sung: the one saved with the card, or for older
 * cards the first time that line appears in the song. Null when the song has no timings.
 */
export function useCardMoment({ spotifyTrackId, exampleLyric, savedStartMs }: CardMomentSource) {
  const [lookedUp, setLookedUp] = useState<{ key: string; ms: number | null } | null>(null);
  const key = `${spotifyTrackId ?? ""}|${exampleLyric ?? ""}`;
  const playable = canPlayInSong(useMusicService(), spotifyTrackId);

  useEffect(() => {
    if (savedStartMs != null || !spotifyTrackId || !exampleLyric?.trim()) {
      return;
    }
    let cancelled = false;
    loadLyricTimings(spotifyTrackId)
      .then((map) => {
        if (!cancelled) {
          setLookedUp({ key, ms: map.get(lyricLineKey(exampleLyric))?.[0] ?? null });
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [exampleLyric, key, savedStartMs, spotifyTrackId]);

  if (!playable) {
    // Nothing can play the moment, so no play controls are offered for it.
    return null;
  }
  if (savedStartMs != null) {
    return savedStartMs;
  }
  return lookedUp?.key === key ? lookedUp.ms : null;
}

/** When the line starting at ``startMs`` ends: the start of whatever is sung next, if known. */
export function useLineEnd(
  spotifyTrackId: string | null | undefined,
  startMs: number | null,
): number | null {
  const [found, setFound] = useState<{ key: string; ms: number | null } | null>(null);
  const key = `${spotifyTrackId ?? ""}|${startMs ?? ""}`;

  useEffect(() => {
    if (!spotifyTrackId || startMs === null) {
      return;
    }
    let cancelled = false;
    loadLyricTimings(spotifyTrackId)
      .then((map) => {
        let next: number | null = null;
        for (const moments of map.values()) {
          for (const moment of moments) {
            if (moment > startMs && (next === null || moment < next)) {
              next = moment;
            }
          }
        }
        if (!cancelled) {
          setFound({ key, ms: next });
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [key, spotifyTrackId, startMs]);

  return found?.key === key ? found.ms : null;
}

function selectionLineIndex(selection: LyricsSelection): [number, number] | null {
  const match = selection.id.match(/^(?:verse|word|range):(\d+)-(\d+)/);
  return match ? [Number(match[1]), Number(match[2])] : null;
}

/** Looks up when a selected word or line is sung, so it can link to that moment of the song. */
export function useLyricTimings(spotifyTrackId: string | undefined, stanzas: string[]) {
  const [timings, setTimings] = useState<Timings | null>(
    spotifyTrackId ? (timingsCache.get(spotifyTrackId) ?? null) : null,
  );
  const playable = canPlayInSong(useMusicService(), spotifyTrackId);

  useEffect(() => {
    if (!spotifyTrackId || stanzas.length === 0 || timingsCache.has(spotifyTrackId)) {
      return;
    }
    let cancelled = false;

    loadLyricTimings(spotifyTrackId)
      .then((map) => {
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
      if (!playable || !timings || !index) {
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
    [playable, stanzas, timings],
  );

  /** When the line that starts at ``startMs`` ends: the start of whatever is sung next. */
  const endMsFor = useCallback(
    (startMs: number | null): number | null => {
      if (startMs === null || !timings) {
        return null;
      }
      let next: number | null = null;
      for (const moments of timings.values()) {
        for (const moment of moments) {
          if (moment > startMs && (next === null || moment < next)) {
            next = moment;
          }
        }
      }
      return next;
    },
    [timings],
  );

  /** When every shown line is sung, for following along; a repeated line gets its own repeat. */
  const lineStarts = useMemo(() => {
    const starts: { lineId: string; startMs: number }[] = [];
    if (!playable || !timings) {
      return starts;
    }
    const seen = new Map<string, number>();
    stanzas.forEach((stanza, stanzaIndex) => {
      stanza.split("\n").forEach((line, lineIndex) => {
        const key = lyricLineKey(line);
        const moments = timings.get(key);
        const earlier = seen.get(key) ?? 0;
        seen.set(key, earlier + 1);
        // A line shown more often than it is timed has no moment of its own.
        if (moments && earlier < moments.length) {
          starts.push({ lineId: verseSelectionId(stanzaIndex, lineIndex), startMs: moments[earlier] });
        }
      });
    });
    return starts;
  }, [playable, stanzas, timings]);

  return {
    startMsFor,
    endMsFor,
    lineStarts,
    /** Whether this account's music service can play the song from inside the app at all. */
    playable,
    /** Whether the song's timings have arrived, and whether it has any. */
    loaded: timings !== null,
    timed: (timings?.size ?? 0) > 0,
  };
}
