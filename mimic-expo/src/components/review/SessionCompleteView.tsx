import { Pressable, Text, View } from "react-native";

type SessionCompleteViewProps = {
  label: string;
  reviewedToday: number;
  dueToday: number;
  onDone: () => void;
};

export function SessionCompleteView({
  label,
  reviewedToday,
  dueToday,
  onDone,
}: SessionCompleteViewProps) {
  return (
    <View className="flex-1 items-center justify-center px-6">
      <Text className="text-[48px]">🎉</Text>
      <Text className="mt-4 text-center text-[24px] font-bold text-white">
        Session complete
      </Text>
      <Text className="mt-3 text-center text-[16px] leading-7 text-[#888888]">
        You reviewed {reviewedToday} of {dueToday} {label.toLowerCase()} cards
        scheduled for today.
      </Text>

      <Pressable
        className="mt-8 w-full items-center bg-white py-4 active:opacity-90"
        onPress={onDone}
      >
        <Text className="text-[16px] font-bold text-black">Back to daily review</Text>
      </Pressable>
    </View>
  );
}
