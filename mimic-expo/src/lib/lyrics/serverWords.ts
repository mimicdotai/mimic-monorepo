/**
 * Languages written without spaces between words. The server splits their lines into real
 * words, and each word comes with its class and reading, so nothing is guessed on the phone.
 */
const SERVER_WORD_LANGUAGES = new Set(["ja", "zh"]);

export function hasServerWords(language: string | null | undefined): boolean {
  return SERVER_WORD_LANGUAGES.has((language ?? "").trim().toLowerCase());
}

/**
 * Whether the app asks the server for word information about a song in this language.
 * Languages split on spaces ask for class and rating. Japanese asks too, for the rating
 * only. Chinese words come with both already.
 */
export function asksForWordInfo(language: string | null | undefined): boolean {
  const code = (language ?? "").trim().toLowerCase();
  return code.length > 0 && code !== "zh";
}
