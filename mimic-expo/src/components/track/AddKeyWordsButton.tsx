import { FontAwesome5 } from "@expo/vector-icons";
import { useState } from "react";
import { ActivityIndicator, Alert, Pressable, Text } from "react-native";

import { ApiError } from "../../lib/api/client";
import { addKeyWords } from "../../lib/api/flashcards";

/**
 * One tap makes cards for the song's key words: the most sung words that carry meaning and
 * are not on a card yet. What was added is listed afterwards.
 */
export function AddKeyWordsButton({
  spotifyTrackId,
  onAdded,
}: {
  spotifyTrackId: string;
  onAdded: () => void;
}) {
  const [busy, setBusy] = useState(false);

  const add = async () => {
    if (busy) {
      return;
    }
    setBusy(true);
    try {
      const { created } = await addKeyWords(spotifyTrackId);
      if (created.length === 0) {
        Alert.alert(
          "No new key words",
          "You already have cards for this song's key words. Tap any other word to add it.",
        );
        return;
      }
      onAdded();
      Alert.alert(
        created.length === 1 ? "1 card added" : `${created.length} cards added`,
        created.map((card) => `${card.front_word} — ${card.meaning}`).join("\n"),
      );
    } catch (error) {
      Alert.alert(
        "Could not add the key words",
        error instanceof ApiError && error.status === 429
          ? "That was a lot of cards in a short time. Wait a minute and try again."
          : "Please check your connection and try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <Pressable
      className="mb-3 flex-row items-center justify-center border border-white py-3 active:opacity-70"
      onPress={add}
      disabled={busy}
      accessibilityRole="button"
      accessibilityLabel="Add this song's key words as cards"
    >
      {busy ? (
        <ActivityIndicator color="#ffffff" size="small" />
      ) : (
        <FontAwesome5 name="magic" size={13} color="#ffffff" />
      )}
      <Text className="ml-3 text-[15px] font-bold text-white">
        {busy ? "Adding key words…" : "Add the key words"}
      </Text>
    </Pressable>
  );
}
