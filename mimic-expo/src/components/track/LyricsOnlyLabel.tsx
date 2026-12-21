import { FontAwesome5 } from "@expo/vector-icons";
import { Text, View } from "react-native";

/**
 * Marks a song in a list that has lyrics to read but no play-along, so the missing Play
 * button on its page is expected and does not look like a fault.
 */
export function LyricsOnlyLabel() {
  return (
    <View
      className="mt-1.5 flex-row items-center"
      accessibilityLabel="Lyrics only. This song cannot be played along."
    >
      <FontAwesome5 name="align-left" size={9} color="#888888" />
      <Text className="ml-1.5 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
        Lyrics only
      </Text>
    </View>
  );
}
