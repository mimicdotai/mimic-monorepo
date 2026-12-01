import { Pressable, Text, View } from "react-native";

import type { DailyDeck } from "../../lib/api/flashcards";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import { deckLabel } from "../../lib/flashcards/deckLabels";
import { getDeckEmptyMessage } from "../../lib/flashcards/reviewQueue";

type DailyDeckCardProps = {
  deck: DailyDeck;
  onPress: () => void;
};

export function DailyDeckCard({ deck, onPress }: DailyDeckCardProps) {
  // Share of today's work done: reviews finished against those still waiting.
  const todayTotal = deck.reviewed_today + deck.remaining_today;
  const progress = todayTotal > 0 ? deck.reviewed_today / todayTotal : 0;
  const canReview = deck.remaining_today > 0;
  const status = getDeckEmptyMessage(deck);
  const studyLanguage = useStudyLanguage();

  return (
    <View className="mb-4 border border-[#333333] px-4 py-5">
      <View className="flex-row items-start justify-between">
        <View className="flex-1 pr-4">
          <Text className="text-[28px] font-bold text-white">
            {deckLabel(studyLanguage, deck.deck_type)}
          </Text>
          <Text className="mt-1 text-[14px] text-[#888888]">{deck.label}</Text>
        </View>

        <View className="items-end">
          <Text className="text-[18px] font-bold text-white">
            {deck.mastered}/{deck.total}
          </Text>
          <Text className="mt-1 text-[11px] text-[#666666]">mastered</Text>
        </View>
      </View>

      <Text className="mt-4 text-[14px] text-[#888888]">{deck.description}</Text>

      <View className="mt-4 flex-row items-center gap-4">
        <View className="flex-row items-center gap-1.5">
          <View className="h-2 w-2 rounded-full bg-[#4da3ff]" />
          <Text className="text-[13px] text-[#888888]">New {deck.new}</Text>
        </View>
        <View className="flex-row items-center gap-1.5">
          <View className="h-2 w-2 rounded-full bg-[#ff5a5a]" />
          <Text className="text-[13px] text-[#888888]">Learning {deck.learning}</Text>
        </View>
        <View className="flex-row items-center gap-1.5">
          <View className="h-2 w-2 rounded-full bg-[#1DB954]" />
          <Text className="text-[13px] text-[#888888]">Review {deck.review}</Text>
        </View>
      </View>

      <View className="mt-4 h-2 overflow-hidden bg-[#222222]">
        <View
          className="h-full bg-[#1DB954]"
          style={{ width: `${progress * 100}%` }}
        />
      </View>

      <Text className="mt-2 text-[13px] font-bold text-white">{status.title}</Text>
      <Text className="mt-1 text-[13px] text-[#888888]">{status.subtitle}</Text>

      {canReview ? (
        <Pressable
          className="mt-5 items-center bg-white py-4 active:opacity-90"
          onPress={onPress}
        >
          <Text className="text-[16px] font-bold text-black">
            Start review · {deck.remaining_today} left
          </Text>
        </Pressable>
      ) : (
        <View className="mt-5 items-center border border-[#333333] py-4">
          <Text className="text-[14px] font-bold text-[#888888]">No reviews due</Text>
        </View>
      )}
    </View>
  );
}
