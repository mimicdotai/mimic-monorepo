/**
 * Languages written without spaces between words. The server splits their lines into real
 * words, and each word comes with its class and reading, so nothing is guessed on the phone.
 */
const SERVER_WORD_LANGUAGES = new Set(["ja", "zh"]);

export function hasServerWords(language: string | null | undefined): boolean {
  return SERVER_WORD_LANGUAGES.has((language ?? "").trim().toLowerCase());
}
