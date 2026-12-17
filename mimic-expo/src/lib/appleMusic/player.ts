import { useSyncExternalStore } from "react";
import { syncClock } from "../playback/clock";

import { apiFetch } from "../api/client";

/**
 * The app's Apple Music player. Apple gives no way to control the Apple Music app, so a line
 * is played by Apple's own web player, loaded in a hidden view mounted at the root
 * (AppleMusicPlayerHost). It needs the listener's Apple Music subscription.
 */

const APPLE_MUSIC_ID_PREFIX = "am.";
const START_TIMEOUT_MS = 15000;

export function isAppleMusicTrackId(trackId: string | null | undefined): boolean {
  return Boolean(trackId?.startsWith(APPLE_MUSIC_ID_PREFIX));
}

export function appleMusicSongId(trackId: string): string {
  return trackId.slice(APPLE_MUSIC_ID_PREFIX.length);
}

/** Why a song could not start, in words for the person using the app. */
export class AppleMusicPlaybackError extends Error {}

/**
 * Apple refused a song marked explicit. Mimic plays through Apple's web player, which follows
 * the setting on the Apple account's web page and not the one in the Apple Music app.
 */
export class AppleMusicExplicitError extends AppleMusicPlaybackError {}

/** Where an Apple account's Content Restrictions are changed. */
export const APPLE_MUSIC_SETTINGS_URL = "https://music.apple.com/account/settings";

type Bridge = { run: (script: string) => void };
type Tokens = {
  developer_token: string;
  music_user_token: string;
  /** The account's own setting for songs marked explicit; null when not known. */
  explicit_allowed?: boolean | null;
};
type PendingStart = {
  nonce: number;
  resolve: () => void;
  reject: (error: Error) => void;
  timer: ReturnType<typeof setTimeout>;
};

let bridge: Bridge | null = null;
let pageLoaded = false;
let tokens: Tokens | null = null;
let everUsed = false;
let active = false;
let nonce = 0;
let pending: PendingStart | null = null;
let queued: { songId: string; seconds: number; nonce: number } | null = null;
const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Whether the hidden player should be loaded at all (only once a line was asked for). */
export function useAppleMusicPlayerMounted(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => everUsed,
    () => everUsed,
  );
}

/** Whether the Apple Music player was the last thing asked to play. */
export function isAppleMusicPlayerActive(): boolean {
  return active;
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

/** Hand the queued request to the page once the page, the bridge and the tokens are there. */
function flush(): void {
  if (!bridge || !pageLoaded || !tokens || !queued) {
    return;
  }
  const request = queued;
  queued = null;
  bridge.run(
    `window.mimicConfigure(${JSON.stringify(tokens.developer_token)}, ${JSON.stringify(tokens.music_user_token)}, ${JSON.stringify(tokens.explicit_allowed ?? null)});` +
      `window.mimicPlay(${JSON.stringify(request.songId)}, ${request.seconds}, ${request.nonce}); true;`,
  );
}

export function attachAppleMusicBridge(next: Bridge | null): void {
  bridge = next;
  flush();
}

const REASONS: Record<string, string> = {
  preview:
    "Only a 30 second sample of this song could be played. Playing a line needs an active Apple Music subscription.",
  protected: "This phone could not start Apple Music's protected playback inside Mimic.",
};

export function handleAppleMusicMessage(raw: string): void {
  let message: {
    type?: string;
    reason?: string;
    detail?: string;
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
    // Where the song is, a few times a second: keeps the lyrics in step with it.
    if (typeof message.seconds === "number") {
      syncClock("apple", message.seconds * 1000, message.playing === true);
    }
    return;
  }
  if (message.type === "loaded") {
    pageLoaded = true;
    flush();
    return;
  }
  if (message.type === "started" && pending && message.nonce === pending.nonce) {
    settle();
    return;
  }
  if (message.type === "error" && pending && (message.nonce === undefined || message.nonce === pending.nonce)) {
    const known = REASONS[message.reason ?? ""];
    if (!known && message.detail?.startsWith("CONTENT_RESTRICTED")) {
      settle(
        new AppleMusicExplicitError(
          "Apple Music is holding back songs marked explicit.\n\n" +
            "1. Open your Apple Music account settings on the web and sign in.\n" +
            "2. Under Content Restrictions, set Music and Podcasts to Explicit.\n" +
            "3. Come back to Mimic and play the line again.",
        ),
      );
      return;
    }
    settle(
      new AppleMusicPlaybackError(
        known ??
          (message.detail === "NOT_FOUND"
            ? "This song is not on Apple Music in your country."
            : `Apple Music could not play this song${message.detail ? ` (${message.detail})` : ""}.`),
      ),
    );
  }
}

async function loadTokens(): Promise<Tokens> {
  if (!tokens) {
    tokens = await apiFetch<Tokens>("/auth/apple-music/player-tokens");
  }
  return tokens;
}

const catalogSongs = new Map<string, string | null>();

/**
 * The Apple Music catalogue id for a song Mimic stores under another service's id (a
 * starter playlist song). Asked from the server once per song.
 */
export async function resolveAppleMusicSong(trackId: string): Promise<string> {
  if (isAppleMusicTrackId(trackId)) {
    return appleMusicSongId(trackId);
  }
  if (!catalogSongs.has(trackId)) {
    try {
      const found = await apiFetch<{ song_id: string | null }>(
        `/tracks/${encodeURIComponent(trackId)}/apple-music-song`,
      );
      catalogSongs.set(trackId, found.song_id);
    } catch {
      throw new AppleMusicPlaybackError("Apple Music could not be searched for this song. Please try again.");
    }
  }
  const songId = catalogSongs.get(trackId);
  if (!songId) {
    throw new AppleMusicPlaybackError("This recording was not found on Apple Music.");
  }
  return songId;
}

/** Forget the signed-in person's tokens (on sign-out). */
export function resetAppleMusicPlayer(): void {
  tokens = null;
  active = false;
}

/** Play a song from a moment. Resolves once it is actually playing there. */
export async function playAppleMusicFrom(songId: string, positionMs: number): Promise<void> {
  settle(new AppleMusicPlaybackError("Another line was started."));
  nonce += 1;
  const request = { songId, seconds: Math.max(0, positionMs) / 1000, nonce };
  active = true;
  if (!everUsed) {
    everUsed = true;
    listeners.forEach((listener) => listener());
  }
  const started = new Promise<void>((resolve, reject) => {
    pending = {
      nonce: request.nonce,
      resolve,
      reject,
      timer: setTimeout(() => {
        settle(new AppleMusicPlaybackError("Apple Music took too long to start. Check your connection."));
      }, START_TIMEOUT_MS),
    };
  });
  try {
    await loadTokens();
  } catch {
    settle(new AppleMusicPlaybackError("Apple Music is not connected. Sign in again to connect it."));
    return started;
  }
  if (pending?.nonce === request.nonce) {
    queued = request;
    flush();
  }
  return started;
}

export function pauseAppleMusic(): void {
  queued = null;
  bridge?.run("window.mimicPause(); true;");
}
