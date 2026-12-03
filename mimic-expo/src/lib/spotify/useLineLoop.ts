import { useCallback, useEffect, useRef, useState } from "react";

import { pausePlayback, playTrackFrom } from "../api/tracks";
import { cancelClipPause, clipClock, clipEndsAt, playSongMoment } from "./playMoment";

const REPEATS = 3;

/**
 * Plays one lyric line several times in a row in Spotify, then pauses.
 * `loopingStartMs` says which line is being repeated, so its button can show "Stop".
 */
export function useLineLoop(spotifyTrackId: string | undefined) {
  const [loopingStartMs, setLoopingStartMs] = useState<number | null>(null);
  const [round, setRound] = useState(0);
  const run = useRef(0);

  const stopLoop = useCallback(() => {
    run.current += 1;
    setLoopingStartMs(null);
    setRound(0);
  }, []);

  // Leaving the screen ends the loop.
  useEffect(() => () => void (run.current += 1), []);

  const startLoop = useCallback(
    async (startMs: number, endMs: number | null) => {
      if (!spotifyTrackId) {
        return;
      }
      cancelClipPause();
      const mine = (run.current += 1);
      setLoopingStartMs(startMs);

      for (let pass = 1; pass <= REPEATS; pass += 1) {
        setRound(pass);
        const askedAt = Date.now();
        if (pass === 1) {
          // The first play explains itself if Spotify is closed or not Premium.
          if (!(await playSongMoment(spotifyTrackId, startMs))) {
            break;
          }
        } else {
          try {
            await playTrackFrom(spotifyTrackId, Math.max(0, startMs - 500));
          } catch {
            break;
          }
        }
        if (run.current !== mine) {
          return;
        }
        // Each repeat ends exactly where a single "Play line" would.
        const wait = Math.max(
          clipEndsAt(clipClock(spotifyTrackId, askedAt), startMs, endMs) - Date.now(),
          300,
        );
        await new Promise((resolve) => setTimeout(resolve, wait));
        if (run.current !== mine) {
          return;
        }
        if (pass === REPEATS) {
          // The last repeat is over: stop, rather than letting the song run on.
          pausePlayback().catch(() => {});
        }
      }
      if (run.current === mine) {
        setLoopingStartMs(null);
        setRound(0);
      }
    },
    [spotifyTrackId],
  );

  return { loopingStartMs, round, repeats: REPEATS, startLoop, stopLoop };
}
