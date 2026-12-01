import { Text, View } from "react-native";

type ReviewSessionHeaderProps = {
  label: string;
  reviewedToday: number;
  remainingToday: number;
  cardsInSession: number;
  newCount: number;
  learningCount: number;
  reviewCount: number;
};

export function ReviewSessionHeader({
  label,
  reviewedToday,
  remainingToday,
  cardsInSession,
  newCount,
  learningCount,
  reviewCount,
}: ReviewSessionHeaderProps) {
  // Today's total is what has been reviewed plus what is still waiting.
  const todayTotal = reviewedToday + remainingToday;
  const progress = todayTotal > 0 ? reviewedToday / todayTotal : 0;

  return (
    <View className="px-4 pb-2">
      <View className="mb-3 flex-row items-center justify-between">
        <Text className="text-[16px] font-bold text-white">{label}</Text>
        <Text className="text-[14px] text-[#888888]">
          {reviewedToday}/{todayTotal} today
        </Text>
      </View>

      <View className="mb-3 h-1.5 overflow-hidden bg-[#222222]">
        <View
          className="h-full bg-[#1DB954]"
          style={{ width: `${progress * 100}%` }}
        />
      </View>

      <View className="flex-row items-center justify-between">
        <View className="flex-row items-center gap-4">
          <View className="flex-row items-center gap-1.5">
            <View className="h-2 w-2 rounded-full bg-[#4da3ff]" />
            <Text className="text-[12px] text-[#888888]">New {newCount}</Text>
          </View>
          <View className="flex-row items-center gap-1.5">
            <View className="h-2 w-2 rounded-full bg-[#ff5a5a]" />
            <Text className="text-[12px] text-[#888888]">Learning {learningCount}</Text>
          </View>
          <View className="flex-row items-center gap-1.5">
            <View className="h-2 w-2 rounded-full bg-[#1DB954]" />
            <Text className="text-[12px] text-[#888888]">Review {reviewCount}</Text>
          </View>
        </View>

        <Text className="text-[12px] text-[#888888]">
          {cardsInSession} in session
        </Text>
      </View>

      {remainingToday > 0 ? (
        <Text className="mt-2 text-[13px] text-[#1DB954]">
          {remainingToday} card{remainingToday === 1 ? "" : "s"} left today
        </Text>
      ) : null}
    </View>
  );
}
