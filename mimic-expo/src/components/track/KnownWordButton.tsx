import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text } from "react-native";

type KnownWordButtonProps = {
  word: string;
  isMarked: boolean;
  onPress: () => void;
};

/** Beside "Create flash card": says the picked word is known already, so it needs no card. */
export function KnownWordButton({ word, isMarked, onPress }: KnownWordButtonProps) {
  return (
    <Pressable
      className={`h-[58px] w-[64px] items-center justify-center border active:opacity-80 ${
        isMarked ? "border-[#1DB954] bg-[#1DB954]/10" : "border-white"
      }`}
      onPress={onPress}
      accessibilityRole="switch"
      accessibilityState={{ checked: isMarked }}
      accessibilityLabel={isMarked ? `${word} is marked as known. Undo` : `I know ${word} already`}
    >
      <FontAwesome5 name="check" size={14} color={isMarked ? "#1DB954" : "#ffffff"} />
      <Text className={`mt-1 text-[11px] font-bold ${isMarked ? "text-[#1DB954]" : "text-white"}`}>
        {isMarked ? "Known" : "I know it"}
      </Text>
    </Pressable>
  );
}
