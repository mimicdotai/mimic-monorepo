import { FontAwesome5 } from "@expo/vector-icons";
import type { BottomTabBarProps } from "@react-navigation/bottom-tabs";
import { Pressable, Text, View } from "react-native";
import { useSyncExternalStore } from "react";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useStudyLanguage } from "../../lib/api/languagePreference";
import { deckLabel, deckSubtitle } from "../../lib/flashcards/deckLabels";
import {
  getFlashcardTabStats,
  subscribeFlashcardTabStats,
} from "../../lib/flashcards/stats";

const TAB_CONFIG: Record<
  string,
  { label: string; subtitle?: string; icon: string; iconFamily?: "solid" }
> = {
  index: { label: "Home", icon: "home" },
  vocabulary: { label: "語彙", subtitle: "Vocabulary", icon: "book" },
  phrases: { label: "歌詞", subtitle: "Phrases", icon: "comment" },
  settings: { label: "Settings", icon: "cog" },
};

export function HomeTabBar({ state, navigation }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  const tabStats = useSyncExternalStore(
    subscribeFlashcardTabStats,
    getFlashcardTabStats,
    getFlashcardTabStats,
  );

  const studyLanguage = useStudyLanguage();

  return (
    <View
      className="flex-row border-t border-[#222222] bg-black px-2 pt-2"
      style={{ paddingBottom: Math.max(insets.bottom, 8) }}
    >
      {state.routes.map((route, index) => {
        const isFocused = state.index === index;
        const baseConfig = TAB_CONFIG[route.name] ?? {
          label: route.name,
          icon: "circle",
        };
        // The two decks are titled in the language being studied.
        const config =
          route.name === "vocabulary" || route.name === "phrases"
            ? {
                ...baseConfig,
                label: deckLabel(studyLanguage, route.name),
                subtitle: deckSubtitle(studyLanguage, route.name) ?? undefined,
              }
            : baseConfig;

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

        const subtitle =
          route.name === "vocabulary" && tabStats.vocabulary.total > 0
            ? config.subtitle
            : route.name === "phrases" && tabStats.phrases.total > 0
              ? config.subtitle
              : config.subtitle;

        return (
          <Pressable
            key={route.key}
            className="flex-1 items-center px-1 py-2 active:opacity-70"
            onPress={onPress}
          >
            {route.name === "vocabulary" && isFocused ? (
              <View className="mb-1 rounded-md bg-white px-3 py-1.5">
                <Text className="text-[11px] font-bold text-black" numberOfLines={1}>
                  {deckLabel(studyLanguage, "vocabulary")}
                </Text>
                {subtitle ? (
                  <Text className="text-[10px] text-black/70" numberOfLines={1}>
                    {subtitle}
                  </Text>
                ) : null}
              </View>
            ) : route.name === "phrases" && isFocused ? (
              <View className="mb-1 rounded-md bg-white px-3 py-1.5">
                <Text className="text-[11px] font-bold text-black" numberOfLines={1}>
                  {deckLabel(studyLanguage, "phrases")}
                </Text>
                {subtitle ? (
                  <Text className="text-[10px] text-black/70" numberOfLines={1}>
                    {subtitle}
                  </Text>
                ) : null}
              </View>
            ) : route.name === "index" && isFocused ? (
              <View className="mb-1 rounded-md bg-white px-3 py-1.5">
                <FontAwesome5 name="home" size={16} color="#000000" />
              </View>
            ) : (
              <FontAwesome5
                name={config.icon}
                size={16}
                color={isFocused ? "#ffffff" : "#666666"}
                style={{ marginBottom: 4 }}
              />
            )}
            {route.name === "vocabulary" && isFocused ? null : route.name ===
              "phrases" && isFocused ? null : (
              <>
                <Text
                  className={`text-[11px] font-bold ${
                    isFocused ? "text-white" : "text-[#666666]"
                  }`}
                >
                  {config.label}
                </Text>
                {subtitle ? (
                  <Text className="text-[10px] text-[#666666]">{subtitle}</Text>
                ) : null}
              </>
            )}
          </Pressable>
        );
      })}
    </View>
  );
}
