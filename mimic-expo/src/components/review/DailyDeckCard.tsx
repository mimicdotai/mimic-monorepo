import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text, View } from "react-native";

import type { DailyDeck } from "../../lib/api/flashcards";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import { deckLabel } from "../../lib/flashcards/deckLabels";
import { getDeckEmptyMessage } from "../../lib/flashcards/reviewQueue";

type DailyDeckCardProps = {
  deck: DailyDeck;
  onPress: () => void;
  /** For a deck the user made: opens rename and delete. */
  onManage?: () => void;
  /** Offered once the deck is done for today: go through its studied cards again. */
  onPractice?: () => void;
};

export function DailyDeckCard({ deck, onPress, onManage, onPractice }: DailyDeckCardProps) {
  // Share of today's work done: reviews finished against those still waiting.
  const todayTotal = deck.reviewed_today + deck.remaining_today;
  const progress = todayTotal > 0 ? deck.reviewed_today / todayTotal : 0;
  const canReview = deck.remaining_today > 0;
  const status = getDeckEmptyMessage(deck);
  const studyLanguage = useStudyLanguage();
  const isOwnDeck = Boolean(deck.deck_id);

  return (
    <View className="mb-3 border border-[#333333] px-4 py-3">
      <View className="flex-row items-start justify-between">
        <View className="flex-1 pr-4">
          <Text className="text-[22px] font-bold text-white" numberOfLines={1}>
            {isOwnDeck ? deck.label : deckLabel(studyLanguage, deck.deck_type)}
          </Text>
          <Text className="mt-0.5 text-[13px] text-[#888888]" numberOfLines={1}>
            {isOwnDeck
              ? `Your deck · ${deck.selection_type === "word" ? "Words" : "Phrases"}`
              : `${deck.label} · ${deck.description}`}
          </Text>
        </View>

        {onManage ? (
          <Pressable
            className="mr-3 h-8 w-8 items-center justify-center border border-[#333333] active:opacity-70"
            onPress={onManage}
            accessibilityRole="button"
            accessibilityLabel={`Rename or delete the deck ${deck.label}`}
          >
            <FontAwesome5 name="pen" size={11} color="#888888" />
          </Pressable>
        ) : null}

        <View className="items-end">
          <Text className="text-[16px] font-bold text-white">
            {deck.mastered}/{deck.total}
          </Text>
          <Text className="text-[11px] text-[#666666]">mastered</Text>
        </View>
      </View>

      <View className="mt-2.5 flex-row items-center gap-4">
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

      <View className="mt-2.5 h-1.5 overflow-hidden bg-[#222222]">
        <View
          className="h-full bg-[#1DB954]"
          style={{ width: `${progress * 100}%` }}
        />
      </View>

      <Text className="mt-2 text-[13px] font-bold text-white">{status.title}</Text>

      {canReview ? (
        <Pressable
          className="mt-3 items-center bg-white py-3 active:opacity-90"
          onPress={onPress}
        >
          <Text className="text-[15px] font-bold text-black">
            Start review · {deck.remaining_today} left
          </Text>
        </Pressable>
      ) : onPractice && deck.total - deck.new > 0 ? (
        // Done for today, with cards studied before: practising them is what is left to do.
        <Pressable
          className="mt-3 flex-row items-center justify-center border border-[#1DB954] py-3 active:opacity-80"
          onPress={onPractice}
          accessibilityRole="button"
          accessibilityLabel="Practice this deck"
        >
          <FontAwesome5 name="dumbbell" size={13} color="#1DB954" />
          <Text className="ml-2 text-[15px] font-bold text-[#1DB954]">Practice</Text>
        </Pressable>
      ) : (
        <View className="mt-3 items-center border border-[#333333] py-3">
          <Text className="text-[14px] font-bold text-[#888888]">No reviews due</Text>
        </View>
      )}
    </View>
  );
}
