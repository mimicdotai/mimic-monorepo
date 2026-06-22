import { Pressable, Text, View } from "react-native";

import type { ReviewRating } from "../../lib/api/flashcards";

const RATING_OPTIONS: {
  rating: ReviewRating;
  intervalLabel: string;
  label: string;
  color: string;
  backgroundColor: string;
}[] = [
  {
    rating: "again",
    intervalLabel: "<1min",
    label: "Again",
    color: "#ffffff",
    backgroundColor: "#ff4444",
  },
  {
    rating: "hard",
    intervalLabel: "<6min",
    label: "Hard",
    color: "#ffffff",
    backgroundColor: "#4da3ff",
  },
  {
    rating: "good",
    intervalLabel: "<10min",
    label: "Good",
    color: "#000000",
    backgroundColor: "#1DB954",
  },
  {
    rating: "easy",
    intervalLabel: "3d",
    label: "Easy",
    color: "#ffffff",
    backgroundColor: "#9b59b6",
  },
];

type ReviewRatingButtonsProps = {
  disabled?: boolean;
  onRate: (rating: ReviewRating) => void;
};

export function ReviewRatingButtons({
  disabled = false,
  onRate,
}: ReviewRatingButtonsProps) {
  return (
    <View className="flex-row gap-2 px-4">
      {RATING_OPTIONS.map((option) => (
        <Pressable
          key={option.rating}
          className="flex-1 items-center py-3 active:opacity-80 disabled:opacity-50"
          disabled={disabled}
          onPress={() => onRate(option.rating)}
          style={{ backgroundColor: option.backgroundColor }}
        >
          <Text
            className="text-[11px] font-bold"
            style={{ color: option.color }}
          >
            {option.intervalLabel}
          </Text>
          <Text
            className="mt-1 text-[14px] font-bold"
            style={{ color: option.color }}
          >
            {option.label}
          </Text>
        </Pressable>
      ))}
    </View>
  );
}
