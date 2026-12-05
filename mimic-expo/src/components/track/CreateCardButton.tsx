import { FontAwesome5 } from "@expo/vector-icons";
import { ActivityIndicator, Pressable, Text, View } from "react-native";

type CreateCardButtonProps = {
  /** The word, phrase or line picked in the lyrics; null when nothing is picked. */
  selectedText: string | null;
  isGenerating: boolean;
  onPress: () => void;
};

/**
 * The step after picking something in the lyrics. With nothing picked it is a quiet outline
 * that says what to do first; once something is picked it fills in and names what the card
 * will be made from, so the next step is obvious.
 */
export function CreateCardButton({ selectedText, isGenerating, onPress }: CreateCardButtonProps) {
  const text = selectedText?.trim() ?? "";
  const ready = text.length > 0;

  return (
    <Pressable
      className={`h-[58px] flex-1 flex-row items-center justify-center px-3 active:opacity-80 disabled:opacity-60 ${
        ready ? "bg-white" : "border border-[#444444]"
      }`}
      disabled={isGenerating}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={ready ? `Create a flash card from ${text}` : "Tap a word first, then create a flash card"}
    >
      {isGenerating ? (
        <ActivityIndicator color={ready ? "#000000" : "#ffffff"} />
      ) : ready ? (
        <>
          <FontAwesome5 name="plus" size={14} color="#000000" />
          <View className="ml-3 flex-shrink">
            <Text className="text-[16px] font-bold text-black">Create flash card</Text>
            <Text className="text-[13px] text-[#444444]" numberOfLines={1}>
              {text}
            </Text>
          </View>
        </>
      ) : (
        <Text className="text-[15px] font-bold text-[#888888]">Tap a word to make a card</Text>
      )}
    </Pressable>
  );
}
