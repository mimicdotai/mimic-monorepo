import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ApiError } from "../lib/api/client";
import {
  fetchFlashcards,
  fetchReviewStreak,
  type Flashcard,
  type ReviewStreak,
} from "../lib/api/flashcards";
import { fetchLanguagePreference } from "../lib/api/languagePreference";

const STAGES = [
  { key: "new", label: "New", color: "#4da3ff" },
  { key: "learning", label: "Learning", color: "#ff5a5a" },
  { key: "review", label: "Review", color: "#ffd166" },
  { key: "mastered", label: "Mastered", color: "#1DB954" },
] as const;

const DAY_LETTERS = ["S", "M", "T", "W", "T", "F", "S"];

function StatBox({ value, label }: { value: string | number; label: string }) {
  return (
    <View className="flex-1 border border-[#333333] px-3 py-4">
      <Text className="text-[26px] font-bold text-white">{value}</Text>
      <Text className="mt-1 text-[12px] text-[#888888]">{label}</Text>
    </View>
  );
}

function SectionTitle({ children }: { children: string }) {
  return (
    <Text className="mb-3 mt-6 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
      {children}
    </Text>
  );
}

export default function AnalyticsScreen() {
  const insets = useSafeAreaInsets();
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [cards, setCards] = useState<Flashcard[]>([]);
  const [streak, setStreak] = useState<ReviewStreak | null>(null);

  const load = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const preference = await fetchLanguagePreference();
      const [list, streakResponse] = await Promise.all([
        fetchFlashcards({ language: preference.language ?? undefined, includeSuspended: true }),
        fetchReviewStreak(),
      ]);
      setCards(list.flashcards);
      setStreak(streakResponse);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }
      setLoadError("Could not load your analytics.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  const words = cards.filter((card) => card.selection_type === "word").length;
  const phrases = cards.length - words;

  const stageCounts = STAGES.map((stage) => ({
    ...stage,
    count: cards.filter((card) => (card.srs_state ?? "new") === stage.key).length,
  }));

  // Cards added on each of the last seven days, oldest first.
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const week = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(today);
    day.setDate(today.getDate() - (6 - index));
    const next = new Date(day);
    next.setDate(day.getDate() + 1);
    const count = cards.filter((card) => {
      const created = new Date(card.created_at).getTime();
      return created >= day.getTime() && created < next.getTime();
    }).length;
    return { letter: DAY_LETTERS[day.getDay()], count };
  });
  const weekMax = Math.max(1, ...week.map((day) => day.count));
  const weekTotal = week.reduce((sum, day) => sum + day.count, 0);

  const bySong = new Map<string, { title: string; artist: string; count: number }>();
  for (const card of cards) {
    const id = card.source.spotify_track_id;
    const entry = bySong.get(id) ?? {
      title: card.source.track_name,
      artist: card.source.artist_name,
      count: 0,
    };
    entry.count += 1;
    bySong.set(id, entry);
  }
  const topSongs = [...bySong.values()].sort((a, b) => b.count - a.count).slice(0, 5);

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center px-4 py-4">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => router.back()}
          accessibilityRole="button"
          accessibilityLabel="Back"
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>
        <Text className="ml-2 text-[18px] font-bold text-white">Analytics</Text>
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : loadError ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">{loadError}</Text>
          <Pressable className="border border-white px-6 py-3 active:opacity-80" onPress={load}>
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : (
        <ScrollView
          className="flex-1 px-4"
          contentContainerClassName="pb-8"
          showsVerticalScrollIndicator={false}
        >
          <Pressable
            className="mb-4 flex-row items-center border border-white p-4 active:opacity-80"
            onPress={() => router.push("/sentence-builder")}
            accessibilityRole="button"
            accessibilityLabel="Sentence builder. Build sentences from the words you are learning."
          >
            <View className="h-12 w-12 items-center justify-center border border-[#333333]">
              <FontAwesome5 name="stream" size={18} color="#1DB954" />
            </View>
            <View className="ml-4 flex-1">
              <Text className="text-[18px] font-bold text-white">Sentence builder</Text>
              <Text className="mt-1 text-[13px] leading-5 text-[#888888]">
                Build sentences from the words you are learning.
              </Text>
            </View>
            <FontAwesome5 name="chevron-right" size={14} color="#888888" />
          </Pressable>
          <View className="flex-row gap-3">
            <StatBox value={streak?.current_streak ?? 0} label="Day streak" />
            <StatBox value={streak?.longest_streak ?? 0} label="Best streak" />
            <StatBox value={streak?.reviews_today ?? 0} label="Reviews today" />
          </View>

          <SectionTitle>Your cards</SectionTitle>
          <View className="flex-row gap-3">
            <StatBox value={cards.length} label="Cards" />
            <StatBox value={words} label="Words" />
            <StatBox value={phrases} label="Phrases" />
          </View>

          <SectionTitle>Progress</SectionTitle>
          <View className="border border-[#333333] p-4">
            {cards.length > 0 ? (
              <View className="h-3 flex-row overflow-hidden bg-[#222222]">
                {stageCounts.map((stage) => (
                  <View
                    key={stage.key}
                    style={{ flex: stage.count, backgroundColor: stage.color }}
                  />
                ))}
              </View>
            ) : null}
            {stageCounts.map((stage) => (
              <View key={stage.key} className="mt-3 flex-row items-center">
                <View className="h-2 w-2 rounded-full" style={{ backgroundColor: stage.color }} />
                <Text className="ml-2 flex-1 text-[14px] text-[#bbbbbb]">{stage.label}</Text>
                <Text className="text-[14px] font-bold text-white">{stage.count}</Text>
              </View>
            ))}
          </View>

          <SectionTitle>Cards added this week</SectionTitle>
          <View className="border border-[#333333] p-4">
            <View className="h-24 flex-row items-end gap-2">
              {week.map((day, index) => (
                <View key={index} className="flex-1 items-center justify-end">
                  <Text className="mb-1 text-[11px] text-[#888888]">{day.count || ""}</Text>
                  <View
                    className="w-full bg-[#1DB954]"
                    style={{ height: Math.max(2, (day.count / weekMax) * 64), opacity: day.count ? 1 : 0.25 }}
                  />
                </View>
              ))}
            </View>
            <View className="mt-2 flex-row gap-2">
              {week.map((day, index) => (
                <Text key={index} className="flex-1 text-center text-[11px] text-[#888888]">
                  {day.letter}
                </Text>
              ))}
            </View>
            <Text className="mt-3 text-[13px] text-[#888888]">
              {weekTotal} card{weekTotal === 1 ? "" : "s"} in the last 7 days
            </Text>
          </View>

          <SectionTitle>Songs you learn most from</SectionTitle>
          {topSongs.length === 0 ? (
            <Text className="text-[14px] leading-6 text-[#888888]">
              Save a word from a song and it will show up here.
            </Text>
          ) : (
            topSongs.map((song, index) => (
              <View
                key={`${song.title}-${index}`}
                className="mb-2 flex-row items-center border border-[#333333] px-4 py-3"
              >
                <View className="flex-1 pr-3">
                  <Text className="text-[15px] font-bold text-white" numberOfLines={1}>
                    {song.title}
                  </Text>
                  <Text className="mt-0.5 text-[13px] text-[#888888]" numberOfLines={1}>
                    {song.artist}
                  </Text>
                </View>
                <Text className="text-[14px] font-bold text-[#1DB954]">
                  {song.count} card{song.count === 1 ? "" : "s"}
                </Text>
              </View>
            ))
          )}
        </ScrollView>
      )}

      <StatusBar style="light" />
    </View>
  );
}
