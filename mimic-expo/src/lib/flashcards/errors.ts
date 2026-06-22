import { ApiError } from "../api/client";

export function getFlashcardErrorMessage(
  error: unknown,
  action: "generate" | "save" | "delete",
): string {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return "Your session expired. Please log in again.";
    }

    if (error.status === 429) {
      return "Too many requests. Please wait a minute and try again.";
    }

    if (error.status === 503 || error.status === 504) {
      return action === "generate"
        ? "AI generation timed out. Please try again."
        : action === "delete"
          ? "Could not delete the card. Please try again."
          : "Could not save the card. Please try again.";
    }

    if (error.status === 404) {
      if (action === "generate") {
        return "Could not find lyrics for this track.";
      }
      if (action === "delete") {
        return "This flashcard could not be found.";
      }
    }

    if (error.status === 400) {
      return action === "generate"
        ? "Could not generate card. Set your learning language in settings."
        : action === "save"
          ? "Could not save card. Check your entries and try again."
          : "Could not delete card. Please try again.";
    }
  }

  if (action === "generate") {
    return "Could not generate flashcard. Please try again.";
  }

  if (action === "delete") {
    return "Could not delete flashcard. Please try again.";
  }

  return "Could not save flashcard. Please try again.";
}
