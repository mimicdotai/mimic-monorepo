import { useSyncExternalStore } from "react";

import { stopClock, syncClock } from "../playback/clock";

/**
 * The one YouTube player of the app. Screens ask it to play a video from a moment; the
 * player itself lives in a small panel mounted once at the root (YouTubePlayerHost), because
 * YouTube only allows playback in a player that is visible on screen.
 */

const YOUTUBE_ID_PREFIX = "yt.";
/** How long to wait for YouTube to start before giving up. */
const START_TIMEOUT_MS = 12000;
/** A finished line leaves the screen shortly after, unless another one starts. */
const HIDE_AFTER_PAUSE_MS = 1200;

export function isYouTubeTrack(trackId: string | null | undefined): boolean {
  return Boolean(trackId?.startsWith(YOUTUBE_ID_PREFIX));
}

export function youTubeVideoId(trackId: string): string {
  return trackId.slice(YOUTUBE_ID_PREFIX.length);
}

/** Why a video could not start, in words for the person using the app. */
export class YouTubePlaybackError extends Error {}

/** The video's owner does not let it play inside other apps; it still plays in YouTube. */
export class YouTubeEmbedBlockedError extends YouTubePlaybackError {}

type Bridge = {
  /** Run a line of JavaScript inside the player page. */
  run: (script: string) => void;
};

type PendingStart = {
  nonce: number;
  resolve: () => void;
  reject: (error: Error) => void;
  timer: ReturnType<typeof setTimeout>;
};

let bridge: Bridge | null = null;
let visible = false;
// Once used, the player page stays loaded (hidden) so the next line starts quickly.
let everUsed = false;
let hideTimer: ReturnType<typeof setTimeout> | null = null;
let nonce = 0;
let pending: PendingStart | null = null;
let queued: { videoId: string; seconds: number; nonce: number } | null = null;
const listeners = new Set<() => void>();

function setVisible(next: boolean): void {
  if (visible !== next) {
    visible = next;
    listeners.forEach((listener) => listener());
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Whether the player panel should be on screen. */
export function useYouTubePlayerVisible(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => visible,
    () => visible,
  );
}

/** Whether the player page should be kept loaded at all. */
export function useYouTubePlayerMounted(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => everUsed,
    () => everUsed,
  );
}

export function isYouTubePlayerActive(): boolean {
  return visible;
}

function cancelHide(): void {
  if (hideTimer) {
    clearTimeout(hideTimer);
    hideTimer = null;
  }
}

function send(request: { videoId: string; seconds: number; nonce: number }): void {
  bridge?.run(
    `window.mimicPlay(${JSON.stringify(request.videoId)}, ${request.seconds}, ${request.nonce}); true;`,
  );
}

function settle(error?: Error): void {
  if (!pending) {
    return;
  }
  const { resolve, reject, timer } = pending;
  pending = null;
  clearTimeout(timer);
  if (error) {
    reject(error);
  } else {
    resolve();
  }
}

/** The host calls this once its web page can take commands (and again if it reloads). */
export function attachYouTubeBridge(next: Bridge | null): void {
  bridge = next;
  if (bridge && queued) {
    send(queued);
  }
}

/** The host forwards every message of the player page here. */
export function handleYouTubeMessage(raw: string): void {
  let message: {
    type?: string;
    state?: number;
    code?: number;
    nonce?: number;
    seconds?: number;
    playing?: boolean;
  };
  try {
    message = JSON.parse(raw);
  } catch {
    return;
  }
  if (message.type === "time") {
    // Where the video is, a few times a second: keeps the lyrics in step with it.
    if (typeof message.seconds === "number") {
      syncClock("youtube", message.seconds * 1000, message.playing === true);
    }
    return;
  }
  if (!pending || message.nonce !== pending.nonce) {
    return;
  }
  if (message.type === "state" && message.state === 1) {
    // 1 is "playing": the line has really started.
    queued = null;
    settle();
  } else if (message.type === "error") {
    queued = null;
    settle(
      message.code === 101 || message.code === 150
        ? new YouTubeEmbedBlockedError(
            "The owner of this video doesn't allow it to be played inside other apps.",
          )
        : new YouTubePlaybackError("YouTube could not play this video."),
    );
  }
}

/** Play a video from a moment. Resolves once it is actually playing. */
export function playYouTubeFrom(videoId: string, positionMs: number): Promise<void> {
  settle(new YouTubePlaybackError("Another line was started."));
  nonce += 1;
  const request = { videoId, seconds: Math.max(0, positionMs) / 1000, nonce };
  queued = request;
  cancelHide();
  everUsed = true;
  setVisible(true);
  listeners.forEach((listener) => listener());
  return new Promise<void>((resolve, reject) => {
    pending = {
      nonce: request.nonce,
      resolve,
      reject,
      timer: setTimeout(() => {
        queued = null;
        settle(new YouTubePlaybackError("YouTube took too long to start. Check your connection."));
      }, START_TIMEOUT_MS),
    };
    // If the panel is already up the page takes the command now; otherwise when it is ready.
    send(request);
  });
}

export function pauseYouTube(): void {
  queued = null;
  bridge?.run("window.mimicPause(); true;");
}

/** Pause at the end of a line and put the player away, unless another line follows. */
export function finishYouTubeClip(): void {
  pauseYouTube();
  cancelHide();
  hideTimer = setTimeout(() => {
    hideTimer = null;
    setVisible(false);
  }, HIDE_AFTER_PAUSE_MS);
}

/** Stop the music and take the player off the screen. */
export function closeYouTubePlayer(): void {
  settle(new YouTubePlaybackError("The player was closed."));
  stopClock();
  pauseYouTube();
  cancelHide();
  setVisible(false);
}
