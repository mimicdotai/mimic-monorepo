import { useEffect, useRef, useState } from "react";

/**
 * Where the song being played is right now, for lighting up the line that is being sung.
 *
 * The in-app players (YouTube, Apple Music) report their position several times a second.
 * Spotify plays in another app and reports nothing, so its position is counted forward from
 * the moment it was asked to start.
 */
export type ClockPlayer = "spotify" | "youtube" | "apple";

type Clock = {
  trackId: string;
  player: ClockPlayer;
  positionMs: number;
  at: number;
  /** False while the player says it is paused or loading: the position stands still. */
  running: boolean;
};

let clock: Clock | null = null;
const listeners = new Set<() => void>();

function notify(): void {
  listeners.forEach((listener) => listener());
}

/** A song started (or jumped) to this position. */
export function startClock(trackId: string, positionMs: number, player: ClockPlayer): void {
  clock = { trackId, player, positionMs: Math.max(0, positionMs), at: Date.now(), running: true };
  notify();
}

/** A player reported where it is; ignored unless it is the one playing the current song. */
export function syncClock(player: ClockPlayer, positionMs: number, running: boolean): void {
  if (clock && clock.player === player) {
    clock = { ...clock, positionMs: Math.max(0, positionMs), at: Date.now(), running };
  }
}

/** Playback stopped or paused. */
export function stopClock(): void {
  if (clock) {
    clock = null;
    notify();
  }
}

function positionOf(trackId: string): number | null {
  if (!clock || clock.trackId !== trackId) {
    return null;
  }
  return clock.running ? clock.positionMs + (Date.now() - clock.at) : clock.positionMs;
}

const TICK_MS = 250;

/**
 * Something worked out from this song's position (ms, or null when it is not playing),
 * looked at four times a second. The screen only redraws when the answer changes.
 */
export function usePlaybackValue<T>(
  trackId: string | null | undefined,
  select: (positionMs: number | null) => T,
): T {
  const selectRef = useRef(select);
  selectRef.current = select;
  const [value, setValue] = useState<T>(() => select(null));

  useEffect(() => {
    if (!trackId) {
      setValue(selectRef.current(null));
      return;
    }
    let timer: ReturnType<typeof setInterval> | null = null;
    const read = () => setValue(selectRef.current(positionOf(trackId)));
    const onChange = () => {
      read();
      const active = clock?.trackId === trackId;
      if (active && !timer) {
        timer = setInterval(read, TICK_MS);
      } else if (!active && timer) {
        clearInterval(timer);
        timer = null;
      }
    };
    listeners.add(onChange);
    onChange();
    return () => {
      listeners.delete(onChange);
      if (timer) {
        clearInterval(timer);
      }
    };
  }, [trackId]);

  return value;
}
