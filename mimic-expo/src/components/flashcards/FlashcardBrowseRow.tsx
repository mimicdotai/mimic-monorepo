import { Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";
import {
  flashcardStatusLabel,
  formatPhraseLabel,
  formatWordLabel,
  isFlashcardComplete,
} from "../../lib/flashcards/browse";

type FlashcardBrowseRowProps = {
  card: Flashcard;
  variant: "word" | "verse";
  onPress?: () => void;
};

export function StatusBadge({ card }: { card: Flashcard }) {
  const isComplete = isFlashcardComplete(card);

  return (
    <View
      className={`h-7 items-center justify-center rounded-full border px-3 ${
        isComplete ? "border-[#1DB954] bg-[#1DB954]" : "border-[#555555]"
      }`}
    >
      <Text
        className={`text-[11px] font-bold ${isComplete ? "text-black" : "text-[#bbbbbb]"}`}
      >
        {flashcardStatusLabel(card)}
      </Text>
    </View>
  );
}

export function FlashcardBrowseRow({
  card,
  variant,
  onPress,
}: FlashcardBrowseRowProps) {
  const label = variant === "word" ? formatWordLabel(card) : formatPhraseLabel(card);

  return (
    <Pressable
      className="flex-row items-center border-b border-[#222222] py-4 active:opacity-80"
      onPress={onPress}
    >
      <Text
        className={`flex-1 pr-4 text-white ${
          variant === "word" ? "text-[16px]" : "text-[15px] leading-6"
        }`}
        numberOfLines={variant === "word" ? 2 : 3}
      >
        {label}
      </Text>
      <StatusBadge card={card} />
    </Pressable>
  );
}
