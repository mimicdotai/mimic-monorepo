import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "../../components/settings/ScreenHeader";

const GAMES = [
  {
    route: "/games/speed",
    icon: "bolt",
    title: "Speed round",
    detail: "A word and a meaning. Is it right? Sixty seconds, as many as you can.",
    needs: "Uses the words you have saved",
  },
  {
    route: "/games/listen",
    icon: "headphones",
    title: "Listen and pick",
    detail: "A line plays from one of your songs. Pick the line you heard.",
    needs: "Uses songs with timed lyrics that can be played",
  },
  {
    route: "/games/fill",
    icon: "puzzle-piece",
    title: "Missing word",
    detail: "A line plays with one word left out. Pick the word you heard.",
    needs: "Uses songs with timed lyrics that can be played",
  },
] as const;

/** The mini games, each a minute or two long and separate from the daily reviews. */
export default function GamesScreen() {
  const insets = useSafeAreaInsets();

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Mini games" />
      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
        showsVerticalScrollIndicator={false}
      >
        <Text className="mb-4 mt-2 text-[15px] leading-6 text-[#888888]">
          Quick practice for fun. Games don't change when your cards come up for review.
        </Text>
        {GAMES.map((game) => (
          <Pressable
            key={game.route}
            className="mb-3 flex-row items-center border border-white p-4 active:opacity-80"
            onPress={() => router.push(game.route)}
            accessibilityRole="button"
            accessibilityLabel={`${game.title}. ${game.detail}`}
          >
            <View className="h-12 w-12 items-center justify-center border border-[#333333]">
              <FontAwesome5 name={game.icon} size={18} color="#1DB954" />
            </View>
            <View className="ml-4 flex-1">
              <Text className="text-[18px] font-bold text-white">{game.title}</Text>
              <Text className="mt-1 text-[14px] leading-5 text-[#cccccc]">{game.detail}</Text>
              <Text className="mt-2 text-[12px] text-[#777777]">{game.needs}</Text>
            </View>
            <FontAwesome5 name="chevron-right" size={12} color="#888888" />
          </Pressable>
        ))}
      </ScrollView>
      <StatusBar style="light" />
    </View>
  );
}
