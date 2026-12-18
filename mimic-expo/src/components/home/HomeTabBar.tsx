import { FontAwesome5 } from "@expo/vector-icons";
import type { BottomTabBarProps } from "@react-navigation/bottom-tabs";
import { useSyncExternalStore } from "react";
import { Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useStudyLanguage } from "../../lib/api/languagePreference";
import { deckLabel, deckSubtitle } from "../../lib/flashcards/deckLabels";
import {
  getFlashcardTabStats,
  subscribeFlashcardTabStats,
} from "../../lib/flashcards/stats";

/** Four boxed tabs; the one in view is filled white. */
export function HomeTabBar({ state, navigation }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  const studyLanguage = useStudyLanguage();
  const tabStats = useSyncExternalStore(
    subscribeFlashcardTabStats,
    getFlashcardTabStats,
    getFlashcardTabStats,
  );

  return (
    <View
      className="flex-row bg-black px-3 pt-2"
      style={{ paddingBottom: Math.max(insets.bottom, 8) }}
    >
      {state.routes.map((route, index) => {
        const isFocused = state.index === index;
        const tint = isFocused ? "#000000" : "#ffffff";
        const textTint = isFocused ? "text-black" : "text-white";

        const onPress = () => {
          const event = navigation.emit({
            type: "tabPress",
            target: route.key,
            canPreventDefault: true,
          });
          if (!isFocused && !event.defaultPrevented) {
            navigation.navigate(route.name, route.params);
          }
        };

        let content;
        let label = route.name;
        if (route.name === "vocabulary") {
          // This tab holds the word cards and the phrase cards, so it counts both.
          const total = tabStats.vocabulary.total + tabStats.phrases.total;
          const completed = tabStats.vocabulary.completed + tabStats.phrases.completed;
          const english = "Vocabulary";
          // The English name is only repeated when the title is in another script or language.
          const caption = deckSubtitle(studyLanguage, route.name) ?? "";
          const count = total > 0 ? `${completed}/${total}` : "";
          label = english;
          content = (
            <>
              <Text
                className={`text-[21px] font-bold ${textTint}`}
                numberOfLines={1}
                adjustsFontSizeToFit
              >
                {deckLabel(studyLanguage, route.name)}
              </Text>
              <Text
                className={`mt-0.5 text-[11px] font-bold ${textTint}`}
                numberOfLines={1}
                adjustsFontSizeToFit
                minimumFontScale={0.7}
              >
                {[caption, count].filter(Boolean).join(" ") || english}
              </Text>
            </>
          );
        } else if (route.name === "dictionary") {
          label = "Dictionary";
          content = (
            <>
              <FontAwesome5 name="book-open" size={22} color={tint} />
              <Text className={`mt-1 text-[11px] font-bold ${textTint}`}>Dictionary</Text>
            </>
          );
        } else if (route.name === "settings") {
          label = "Settings";
          content = (
            <>
              <FontAwesome5 name="cog" size={23} color={tint} />
              <Text className={`mt-1 text-[11px] font-bold ${textTint}`}>Settings</Text>
            </>
          );
        } else {
          label = "Home";
          content = <FontAwesome5 name="home" size={26} color={tint} />;
        }

        return (
          <Pressable
            key={route.key}
            className={`h-[72px] flex-1 items-center justify-center border px-1 active:opacity-70 ${
              isFocused ? "rounded-lg border-white bg-white" : "border-white"
            } ${index > 0 ? "ml-2" : ""}`}
            onPress={onPress}
            accessibilityRole="tab"
            accessibilityState={{ selected: isFocused }}
            accessibilityLabel={label}
          >
            {content}
          </Pressable>
        );
      })}
    </View>
  );
}
