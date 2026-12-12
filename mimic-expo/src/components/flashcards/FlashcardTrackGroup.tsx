import { FontAwesome5 } from "@expo/vector-icons";
import { useState } from "react";
import { LayoutAnimation, Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";
import type { FlashcardTrackGroupData } from "../../lib/flashcards/browse";
import { TrackImage } from "../track/TrackImage";
import { FlashcardBrowseRow } from "./FlashcardBrowseRow";

type FlashcardTrackGroupProps = {
  group: FlashcardTrackGroupData;
  variant: "word" | "verse";
  onPreview: (card: Flashcard) => void;
  onEdit: (card: Flashcard) => void;
  onDelete: (card: Flashcard) => void;
};

type CardActionProps = {
  icon: string;
  label: string;
  color?: string;
  onPress: () => void;
};

function CardAction({ icon, label, color = "#ffffff", onPress }: CardActionProps) {
  return (
    <Pressable
      className="flex-1 flex-row items-center justify-center gap-2 py-3 active:opacity-60"
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
    >
      <FontAwesome5 name={icon} size={14} color={color} />
      <Text className="text-[14px] font-bold" style={{ color }}>
        {label}
      </Text>
    </Pressable>
  );
}

export function FlashcardTrackGroup({
  group,
  variant,
  onPreview,
  onEdit,
  onDelete,
}: FlashcardTrackGroupProps) {
  // Tapping a card opens its actions underneath; tapping it again closes them.
  const [openCardId, setOpenCardId] = useState<string | null>(null);

  const toggleCard = (cardId: string) => {
    LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
    setOpenCardId((current) => (current === cardId ? null : cardId));
  };

  return (
    <View className="mb-8">
      <View className="mb-4 flex-row items-center">
        <TrackImage
          spotifyTrackId={group.spotifyTrackId}
          className="h-12 w-12"
          imageSize={64}
          fallbackIconSize={14}
        />
        <Text className="ml-3 flex-1 text-[18px] font-bold text-white" numberOfLines={2}>
          {group.trackName}
        </Text>
      </View>

      <View>
        {group.cards.map((card) => {
          const isOpen = openCardId === card.id;

          return (
            <View key={card.id} className={isOpen ? "bg-white/5" : ""}>
              <FlashcardBrowseRow
                card={card}
                variant={variant}
                onPress={() => toggleCard(card.id)}
              />
              {isOpen ? (
                <View className="flex-row border-b border-[#222222]">
                  <CardAction icon="eye" label="Preview" onPress={() => onPreview(card)} />
                  <CardAction icon="pen" label="Edit" onPress={() => onEdit(card)} />
                  <CardAction
                    icon="trash"
                    label="Delete"
                    color="#ff4444"
                    onPress={() => onDelete(card)}
                  />
                </View>
              ) : null}
            </View>
          );
        })}
      </View>
    </View>
  );
}
