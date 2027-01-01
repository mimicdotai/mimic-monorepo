import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text } from "react-native";

type KnownButtonProps = {
  /** The card's word, for screen readers. Left out where the word is the answer. */
  word?: string;
  /** Whether it is marked as known already; the button then takes the mark off. */
  known: boolean;
  onPress: () => void;
  disabled?: boolean;
  className?: string;
};

/**
 * "I know it", on a card: the learner knows this one already, so it is kept out of reviews
 * and still counts as a word they know. Marked, it reads "Known" and takes the mark off.
 */
export function KnownButton({ word, known, onPress, disabled = false, className }: KnownButtonProps) {
  return (
    <Pressable
      className={`min-h-[44px] flex-row items-center justify-center border px-4 active:opacity-80 disabled:opacity-50 ${
        known ? "border-[#1DB954] bg-[#1DB954]/10" : "border-white"
      } ${className ?? ""}`}
      disabled={disabled}
      onPress={onPress}
      hitSlop={6}
      accessibilityRole="switch"
      accessibilityState={{ checked: known, disabled }}
      accessibilityLabel={
        known
          ? `${word ?? "This card"} is marked as known. Undo`
          : `I know ${word ?? "this one"} already`
      }
    >
      <FontAwesome5 name="check" size={12} color={known ? "#1DB954" : "#ffffff"} />
      <Text className={`ml-2 text-[14px] font-bold ${known ? "text-[#1DB954]" : "text-white"}`}>
        {known ? "Known" : "I know it"}
      </Text>
    </Pressable>
  );
}
