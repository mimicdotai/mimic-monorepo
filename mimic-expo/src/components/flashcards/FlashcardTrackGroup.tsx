import { FontAwesome5 } from "@expo/vector-icons";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";
import type { FlashcardTrackGroupData } from "../../lib/flashcards/browse";
import { TrackImage } from "../track/TrackImage";
import { FlashcardBrowseRow } from "./FlashcardBrowseRow";

type FlashcardTrackGroupProps = {
  group: FlashcardTrackGroupData;
  variant: "word" | "verse";
  onPreview: (card: Flashcard) => void;
  onEdit: (card: Flashcard) => void;
};

export function FlashcardTrackGroup({
  group,
  variant,
  onPreview,
  onEdit,
}: FlashcardTrackGroupProps) {
  const [selectedCardId, setSelectedCardId] = useState(group.cards[0]?.id ?? null);
  const selectedCard =
    group.cards.find((card) => card.id === selectedCardId) ?? group.cards[0] ?? null;

  return (
    <View className="mb-8">
      <View className="mb-4 flex-row items-center justify-between">
        <View className="mr-3 flex-1 flex-row items-center">
          <TrackImage
            spotifyTrackId={group.spotifyTrackId}
            className="h-12 w-12"
            imageSize={64}
            fallbackIconSize={14}
          />
          <Text
            className="ml-3 flex-1 text-[18px] font-bold text-white"
            numberOfLines={2}
          >
            {group.trackName}
          </Text>
        </View>

        <View className="flex-row items-center gap-4">
          <Pressable
            className="items-center active:opacity-70 disabled:opacity-40"
            disabled={!selectedCard}
            onPress={() => selectedCard && onPreview(selectedCard)}
          >
            <FontAwesome5 name="eye" size={16} color="#ffffff" />
            <Text className="mt-1 text-[11px] text-[#888888]">Preview</Text>
          </Pressable>

          <Pressable
            className="items-center active:opacity-70 disabled:opacity-40"
            disabled={!selectedCard}
            onPress={() => selectedCard && onEdit(selectedCard)}
          >
            <FontAwesome5 name="pen" size={16} color="#ffffff" />
            <Text className="mt-1 text-[11px] text-[#888888]">Edit card</Text>
          </Pressable>
        </View>
      </View>

      <View>
        {group.cards.map((card) => (
          <View
            key={card.id}
            className={selectedCardId === card.id ? "bg-white/5" : ""}
          >
            <FlashcardBrowseRow
              card={card}
              variant={variant}
              onPress={() => setSelectedCardId(card.id)}
            />
          </View>
        ))}
      </View>
    </View>
  );
}
