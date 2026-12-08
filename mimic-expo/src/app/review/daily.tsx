import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { showCardsLeft } from "../../lib/widget/cardsLeft";

import { DailyDeckCard } from "../../components/review/DailyDeckCard";
import { ApiError } from "../../lib/api/client";
import { fetchDailyFlashcards } from "../../lib/api/flashcards";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";

const MINI_GAMES = [
  {
    route: "/games/speed",
    icon: "bolt",
    title: "Speed round",
    detail: "Does the meaning match the word? Sixty seconds.",
  },
  {
    route: "/games/listen",
    icon: "headphones",
    title: "Listen and pick",
    detail: "Hear a line from your songs and pick it.",
  },
  {
    route: "/games/fill",
    icon: "puzzle-piece",
    title: "Missing word",
    detail: "Hear a line and pick the word that was left out.",
  },
] as const;

export default function DailyReviewScreen() {
  const insets = useSafeAreaInsets();
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [decks, setDecks] = useState<
    Awaited<ReturnType<typeof fetchDailyFlashcards>>["decks"]
  >([]);

  const loadDaily = useCallback(async (refresh = false) => {
    if (refresh) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }

    setLoadError(null);

    try {
      const languagePreference = await fetchLanguagePreference();
      const response = await fetchDailyFlashcards(
        languagePreference.language ?? undefined,
      );

      setDecks(response.decks);
      // Keep the home-screen widget's count in step, also right after a review.
      void showCardsLeft(response, languagePreference.language ?? null);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load daily review.");
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadDaily();
    }, [loadDaily]),
  );

  const handleOpenDeck = useCallback((selectionType: "word" | "verse") => {
    router.push({
      pathname: "/review/session",
      params: { selectionType },
    });
  }, []);

  const totalRemaining = decks.reduce((sum, deck) => sum + deck.remaining_today, 0);

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center px-4 py-4">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => router.back()}
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>

        <Text className="ml-2 text-[18px] font-bold text-white">Daily review</Text>
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : loadError ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">
            {loadError}
          </Text>
          <Pressable
            className="border border-white px-6 py-3 active:opacity-80"
            onPress={() => loadDaily()}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : (
        <ScrollView
          className="flex-1 px-4"
          contentContainerClassName="pb-6"
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={isRefreshing}
              onRefresh={() => loadDaily(true)}
              tintColor="#ffffff"
            />
          }
        >
          <Text className="mb-2 text-[16px] text-white">
            {totalRemaining > 0
              ? `${totalRemaining} card${totalRemaining === 1 ? "" : "s"} ready to review`
              : "You're caught up for today"}
          </Text>
          <Text className="mb-6 text-[14px] leading-6 text-[#888888]">
            Pick a deck below. Each card shows question → answer → rate how well
            you knew it.
          </Text>

          {decks.map((deck) => (
            <DailyDeckCard
              key={deck.deck_type}
              deck={deck}
              onPress={() => handleOpenDeck(deck.selection_type)}
            />
          ))}

          {/* Quick practice next to the reviews; games never change the review schedule. */}
          <Text className="mb-3 mt-4 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
            Mini games
          </Text>
          {MINI_GAMES.map((game) => (
            <Pressable
              key={game.route}
              className="mb-3 flex-row items-center border border-[#333333] p-4 active:opacity-80"
              onPress={() => router.push(game.route)}
              accessibilityRole="button"
              accessibilityLabel={`${game.title}. ${game.detail}`}
            >
              <View className="h-11 w-11 items-center justify-center border border-[#333333]">
                <FontAwesome5 name={game.icon} size={16} color="#1DB954" />
              </View>
              <View className="ml-4 flex-1">
                <Text className="text-[17px] font-bold text-white">{game.title}</Text>
                <Text className="mt-0.5 text-[14px] leading-5 text-[#888888]">{game.detail}</Text>
              </View>
              <FontAwesome5 name="chevron-right" size={12} color="#888888" />
            </Pressable>
          ))}
        </ScrollView>
      )}

      <StatusBar style="light" />
    </View>
  );
}
