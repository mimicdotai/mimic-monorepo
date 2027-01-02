import { Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";
import {
  flashcardStatusLabel,
  formatPhraseLabel,
  formatWordLabel,
  type FlashcardStatus,
} from "../../lib/flashcards/browse";
import { useCardKnown } from "../../lib/flashcards/knownCards";

type FlashcardBrowseRowProps = {
  card: Flashcard;
  variant: "word" | "verse";
  onPress?: () => void;
};

const STATUS_STYLE: Record<FlashcardStatus, { box: string; text: string }> = {
  New: { box: "border-[#4da3ff]", text: "text-[#4da3ff]" },
  Learning: { box: "border-[#555555]", text: "text-[#bbbbbb]" },
  Completed: { box: "border-[#1DB954] bg-[#1DB954]", text: "text-black" },
};

/** A card marked "I know it": it is out of the reviews, wherever its schedule had got to. */
const KNOWN_STYLE = { box: "border-[#1DB954]", text: "text-[#1DB954]" };

export function StatusBadge({ card }: { card: Flashcard }) {
  const known = useCardKnown(card);
  const status = known ? "Known" : flashcardStatusLabel(card);
  const style = known ? KNOWN_STYLE : STATUS_STYLE[flashcardStatusLabel(card)];

  return (
    <View className={`h-7 items-center justify-center rounded-full border px-3 ${style.box}`}>
      <Text className={`text-[11px] font-bold ${style.text}`}>{status}</Text>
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
