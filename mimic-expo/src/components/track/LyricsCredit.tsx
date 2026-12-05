import { Linking, Text } from "react-native";

import { API_BASE_URL } from "../../lib/config";

/**
 * Says where a song's lyrics and translations come from, under the lyrics, and links to the
 * page where a rights holder can ask for lyrics to be removed.
 */
export function LyricsCredit({ hasTranslation }: { hasTranslation: boolean }) {
  return (
    <Text className="mt-10 text-[12px] leading-5 text-[#666666]">
      Lyrics from LRCLIB.{hasTranslation ? " Translations are made by machine and may be wrong." : ""}{" "}
      Lyrics belong to their writers and publishers.{" "}
      <Text
        className="text-[#888888] underline"
        onPress={() => Linking.openURL(`${API_BASE_URL}/copyright`).catch(() => {})}
        accessibilityRole="link"
      >
        Credits and copyright
      </Text>
    </Text>
  );
}
