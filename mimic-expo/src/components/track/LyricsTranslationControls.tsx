import { FontAwesome5 } from "@expo/vector-icons";
import { ActivityIndicator, Pressable, Text, View } from "react-native";

import type { LyricsTranslationStatus } from "../../lib/lyrics/useLyricsTranslation";

type TranslateButtonProps = {
  status: LyricsTranslationStatus;
  disabled?: boolean;
  onPress: () => void;
};

export function TranslateButton({
  status,
  disabled = false,
  onPress,
}: TranslateButtonProps) {
  const highlighted = status !== "off";

  return (
    <Pressable
      accessibilityRole="switch"
      accessibilityLabel="English translation"
      accessibilityState={{
        checked: status === "on",
        busy: status === "loading",
        disabled,
      }}
      className={`h-[52px] w-[52px] items-center justify-center border active:opacity-80 disabled:opacity-50 ${
        highlighted ? "border-[#1DB954] bg-[#1DB954]/10" : "border-white"
      }`}
      disabled={disabled}
      onPress={onPress}
    >
      {status === "loading" ? (
        <ActivityIndicator color="#1DB954" size="small" />
      ) : (
        <FontAwesome5
          name="language"
          size={18}
          color={highlighted ? "#1DB954" : "#ffffff"}
        />
      )}
    </Pressable>
  );
}

/** Short status message shown just above the footer. */
export function TranslationNotice({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }

  return (
    <View className="px-4 pb-3" pointerEvents="none">
      <View className="border border-[#333333] bg-[#222222] px-4 py-3">
        <Text
          accessibilityLiveRegion="polite"
          className="text-center text-[14px] leading-5 text-white"
        >
          {message}
        </Text>
      </View>
    </View>
  );
}

/** Shown after the last lyric line while translations are visible. */
/**
 * Shown only when a song could not be translated all the way through. That translations are
 * made by machine is said once, in the credit line under the lyrics.
 */
export function TranslationFootnote({ partial }: { partial: boolean }) {
  if (!partial) {
    return null;
  }
  return (
    <Text className="mt-6 text-[12px] leading-5 text-[#888888]">
      Only the first part of this song is translated.
    </Text>
  );
}
