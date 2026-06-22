import { apiFetch } from "./client";

export type LanguagePreference = {
  language: string | null;
  language_name: string | null;
};

export function fetchLanguagePreference(): Promise<LanguagePreference> {
  return apiFetch<LanguagePreference>("/auth/me/language");
}

export function updateLanguagePreference(
  language: string,
): Promise<LanguagePreference> {
  return apiFetch<LanguagePreference>("/auth/me/language", {
    method: "PUT",
    body: JSON.stringify({ language }),
  });
}
