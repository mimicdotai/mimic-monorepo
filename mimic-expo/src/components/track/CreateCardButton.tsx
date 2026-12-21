import { FontAwesome5 } from "@expo/vector-icons";
import { ActivityIndicator, Pressable, Text, View } from "react-native";

type CreateCardButtonProps = {
  /** The word, phrase or line picked in the lyrics; null when nothing is picked. */
  selectedText: string | null;
  /** What the picked text means in English, once known. */
  meaning?: string | null;
  isGenerating: boolean;
  onPress: () => void;
};

/**
 * The step after picking something in the lyrics. With nothing picked it is a quiet outline
 * that says what to do first; once something is picked it fills in and shows the translation
 * the card will carry, so the next step is obvious.
 */
export function CreateCardButton({
  selectedText,
  meaning,
  isGenerating,
  onPress,
}: CreateCardButtonProps) {
  const text = selectedText?.trim() ?? "";
  const ready = text.length > 0;
  // The translation is what the learner is about to save; until it has loaded (or when
  // translations are off) the picked text stands in for it.
  const detail = meaning?.trim() || text;

  return (
    <Pressable
      className={`h-[58px] flex-1 flex-row items-center px-3 active:opacity-80 disabled:opacity-60 ${
        ready && !isGenerating ? "justify-start" : "justify-center"
      } ${ready ? "bg-white" : "border border-[#444444]"}`}
      disabled={isGenerating}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={
        ready ? `Create a flash card from ${text}: ${detail}` : "Tap a word first, then create a flash card"
      }
    >
      {isGenerating ? (
        <ActivityIndicator color={ready ? "#000000" : "#ffffff"} />
      ) : ready ? (
        <>
          <FontAwesome5 name="plus" size={14} color="#000000" />
          {/* From the left edge and across the whole button, so the meaning has the most room. */}
          <View className="ml-3 flex-1">
            <Text className="text-[16px] font-bold text-black">Create flash card</Text>
            <Text className="text-[13px] text-[#444444]" numberOfLines={1}>
              {detail}
            </Text>
          </View>
        </>
      ) : (
        <Text className="text-[15px] font-bold text-[#888888]">Tap a word to make a card</Text>
      )}
    </Pressable>
  );
}
