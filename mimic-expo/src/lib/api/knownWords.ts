import { apiFetch } from "./client";

/** The words the learner marked as known in a language, as they were sung. */
export function fetchKnownWords(language: string): Promise<{ language: string; words: string[] }> {
  return apiFetch(`/known-words?language=${encodeURIComponent(language)}`);
}

export function markWordKnown(word: string, language: string, baseForm?: string): Promise<void> {
  return apiFetch<void>("/known-words", {
    method: "POST",
    body: JSON.stringify({ word, language, ...(baseForm ? { base_form: baseForm } : {}) }),
  });
}

export function unmarkWordKnown(word: string, language: string): Promise<void> {
  return apiFetch<void>(
    `/known-words?word=${encodeURIComponent(word)}&language=${encodeURIComponent(language)}`,
    { method: "DELETE" },
  );
}
