import { useSyncExternalStore } from "react";

import { apiFetch } from "./client";

export type LanguagePreference = {
  language: string | null;
  language_name: string | null;
};

// The language being studied, remembered so every screen can follow a switch at once.
let currentLanguage: string | null = null;
const listeners = new Set<() => void>();

function remember(preference: LanguagePreference): LanguagePreference {
  if (preference.language !== currentLanguage) {
    currentLanguage = preference.language;
    listeners.forEach((listener) => listener());
  }
  return preference;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The language being studied; updates whenever it is loaded or changed anywhere in the app. */
export function useStudyLanguage(): string | null {
  return useSyncExternalStore(
    subscribe,
    () => currentLanguage,
    () => currentLanguage,
  );
}

export function fetchLanguagePreference(): Promise<LanguagePreference> {
  return apiFetch<LanguagePreference>("/auth/me/language").then(remember);
}

export function updateLanguagePreference(
  language: string,
): Promise<LanguagePreference> {
  return apiFetch<LanguagePreference>("/auth/me/language", {
    method: "PUT",
    body: JSON.stringify({ language }),
  }).then(remember);
}
