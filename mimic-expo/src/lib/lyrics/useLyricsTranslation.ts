import * as SecureStore from "expo-secure-store";
import { router } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { fetchLyricsTranslation } from "../api/lyrics";
import { lyricLineKey } from "./formatLyrics";

const PREFERENCE_KEY = "lyrics_show_translation";
const REQUEST_TIMEOUT_MS = 90_000;
const NOTICE_DELAY_MS = 600;
const NOTICE_DURATION_MS = 5_000;

export type LyricsTranslationStatus = "off" | "loading" | "on";

type LoadedTranslation = {
  /** Lyric line key -> English translation. */
  lines: ReadonlyMap<string, string>;
  /** The song's title in English, when there is one. */
  title: string | null;
  partial: boolean;
  /** Set when there is nothing to show; the reason is shown instead. */
  emptyReason: string | null;
};

// Shared by every lyrics screen for the app session.
const translationCache = new Map<string, LoadedTranslation>();
const inFlight = new Map<string, Promise<LoadedTranslation>>();
let preference: boolean | null = null;
const preferenceListeners = new Set<(value: boolean) => void>();

async function readPreference(): Promise<boolean> {
  if (preference !== null) {
    return preference;
  }
  try {
    // Translations are shown unless the user has turned them off.
    preference = (await SecureStore.getItemAsync(PREFERENCE_KEY)) !== "0";
  } catch {
    preference = true;
  }
  return preference;
}

function writePreference(value: boolean): void {
  preference = value;
  preferenceListeners.forEach((listener) => listener(value));
  SecureStore.setItemAsync(PREFERENCE_KEY, value ? "1" : "0").catch(() => {
    // Remembering the choice is a convenience; the in-memory value still applies.
  });
}

function loadTranslation(spotifyTrackId: string): Promise<LoadedTranslation> {
  const cached = translationCache.get(spotifyTrackId);
  if (cached) {
    return Promise.resolve(cached);
  }
  const running = inFlight.get(spotifyTrackId);
  if (running) {
    return running;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const request = fetchLyricsTranslation(spotifyTrackId, controller.signal)
    .then((response) => {
      const lines = new Map<string, string>();
      for (const line of response.lines) {
        if (line.translation) {
          lines.set(lyricLineKey(line.source), line.translation);
        }
      }
      let emptyReason: string | null = null;
      if (response.status === "same_language") {
        emptyReason = "These lyrics are already in English.";
      } else if (lines.size === 0) {
        emptyReason = "Nothing to translate in these lyrics.";
      }
      const loaded: LoadedTranslation = {
        lines,
        title: response.title_translation?.trim() || null,
        partial: response.partial,
        emptyReason,
      };
      translationCache.set(spotifyTrackId, loaded);
      return loaded;
    })
    .finally(() => {
      clearTimeout(timer);
      inFlight.delete(spotifyTrackId);
    });
  inFlight.set(spotifyTrackId, request);
  return request;
}

function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    if (error instanceof Error && error.name === "AbortError") {
      return "Still translating. Tap translate again in a moment.";
    }
    return "No connection. Translations need the internet.";
  }
  switch (error.status) {
    case 404:
      return "No lyrics to translate.";
    case 429:
      return "Too many translations. Try again in a minute.";
    case 503:
      return "Translation isn't available right now.";
    default:
      return "Couldn't translate this song. Tap translate to try again.";
  }
}

type Options = {
  spotifyTrackId: string | undefined;
  /** True while lyric lines are actually on screen. */
  active: boolean;
};

export function useLyricsTranslation({ spotifyTrackId, active }: Options) {
  const [wanted, setWanted] = useState<boolean>(preference ?? false);
  const [loaded, setLoaded] = useState<LoadedTranslation | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const wantedRef = useRef(wanted);
  wantedRef.current = wanted;

  const showNotice = useCallback((message: string | null, autoHide: boolean) => {
    if (noticeTimer.current) {
      clearTimeout(noticeTimer.current);
      noticeTimer.current = null;
    }
    setNotice(message);
    if (message && autoHide) {
      noticeTimer.current = setTimeout(() => setNotice(null), NOTICE_DURATION_MS);
    }
  }, []);

  // Pick up the remembered choice, and follow changes made on another lyrics screen.
  useEffect(() => {
    let cancelled = false;
    readPreference().then((value) => {
      if (!cancelled) {
        setWanted(value);
      }
    });
    preferenceListeners.add(setWanted);
    return () => {
      cancelled = true;
      preferenceListeners.delete(setWanted);
      if (noticeTimer.current) {
        clearTimeout(noticeTimer.current);
      }
    };
  }, []);

  useEffect(() => {
    setLoaded(spotifyTrackId ? (translationCache.get(spotifyTrackId) ?? null) : null);
  }, [spotifyTrackId]);

  useEffect(() => {
    if (!wanted || !active || !spotifyTrackId) {
      setIsLoading(false);
      return;
    }
    const cached = translationCache.get(spotifyTrackId);
    if (cached && !cached.emptyReason) {
      setLoaded(cached);
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    const delayed = setTimeout(() => {
      if (!cancelled) {
        showNotice("Translating lyrics… the first time takes a few seconds.", false);
      }
    }, NOTICE_DELAY_MS);

    loadTranslation(spotifyTrackId)
      .then((result) => {
        if (cancelled) {
          return;
        }
        setLoaded(result);
        if (result.emptyReason) {
          // Nothing to show: go back to off without changing what the user chose.
          setWanted(false);
          showNotice(result.emptyReason, true);
        } else {
          showNotice(null, false);
        }
      })
      .catch((error: unknown) => {
        if (cancelled) {
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }
        setWanted(false);
        showNotice(errorMessage(error), true);
      })
      .finally(() => {
        clearTimeout(delayed);
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
      clearTimeout(delayed);
    };
  }, [wanted, active, spotifyTrackId, showNotice]);

  const toggle = useCallback(() => {
    const next = !wantedRef.current;
    showNotice(null, false);
    writePreference(next);
    setWanted(next);
  }, [showNotice]);

  const hasLines = loaded !== null && !loaded.emptyReason;
  const status: LyricsTranslationStatus =
    wanted && active && isLoading ? "loading" : wanted && hasLines ? "on" : "off";

  return {
    status,
    /** Lyric line key -> translation, only while translations are shown. */
    translations: status === "on" && loaded ? loaded.lines : null,
    /** The song's title in English, only while translations are shown. */
    titleTranslation: status === "on" && loaded ? loaded.title : null,
    partial: status === "on" && loaded ? loaded.partial : false,
    notice,
    toggle,
  };
}
