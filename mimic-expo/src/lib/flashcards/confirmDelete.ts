import { router } from "expo-router";
import { Alert } from "react-native";

import { ApiError } from "../api/client";
import { deleteFlashcard, type Flashcard } from "../api/flashcards";
import { getFlashcardErrorMessage } from "./errors";

/** Asks first, then deletes the card and reports back so the list can drop it. */
export function confirmDeleteFlashcard(card: Flashcard, onDeleted: (card: Flashcard) => void) {
  Alert.alert(
    "Delete card",
    "This will permanently delete the flashcard and its review history.",
    [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: async () => {
          try {
            await deleteFlashcard(card.id);
            onDeleted(card);
          } catch (error) {
            if (error instanceof ApiError && error.status === 401) {
              router.replace("/login");
              return;
            }
            Alert.alert("Delete failed", getFlashcardErrorMessage(error, "delete"));
          }
        },
      },
    ],
  );
}
