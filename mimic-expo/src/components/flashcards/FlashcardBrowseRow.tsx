import { Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";
import {
  formatPhraseLabel,
  formatWordLabel,
} from "../../lib/flashcards/browse";

type FlashcardBrowseRowProps = {
  card: Flashcard;
  variant: "word" | "verse";
  onPress?: () => void;
};

function RepsBadge({
  repsCompleted,
  repsTotal,
}: {
  repsCompleted: number;
  repsTotal: number;
}) {
  const isComplete = repsCompleted >= repsTotal;

  return (
    <View
      className={`h-10 w-10 items-center justify-center rounded-full border ${
        isComplete ? "border-[#1DB954]" : "border-dashed border-[#1DB954]"
      }`}
    >
      <Text className="text-[11px] font-bold text-[#1DB954]">
        {repsCompleted}/{repsTotal}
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
      <RepsBadge
        repsCompleted={card.reps_completed}
        repsTotal={card.reps_total}
      />
    </Pressable>
  );
}
