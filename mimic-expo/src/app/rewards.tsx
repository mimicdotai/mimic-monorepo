import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Modal,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { fetchReviewStreak, type ReviewStreak } from "../lib/api/flashcards";
import {
  isWallpaperUnlocked,
  nextLockedWallpaper,
  saveWallpaper,
  WALLPAPERS,
  type Wallpaper,
} from "../lib/rewards/wallpapers";

/** Wallpapers earned by keeping a review streak; unlocked ones can be saved to the phone. */
export default function RewardsScreen() {
  const insets = useSafeAreaInsets();
  const [streak, setStreak] = useState<ReviewStreak | null>(null);
  const [preview, setPreview] = useState<Wallpaper | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      fetchReviewStreak()
        .then((data) => {
          if (!cancelled) {
            setStreak(data);
          }
        })
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, []),
  );

  const current = streak?.current_streak ?? 0;
  const best = Math.max(streak?.longest_streak ?? 0, current);
  const unlockedCount = WALLPAPERS.filter((item) => isWallpaperUnlocked(item, best)).length;

  const handleSelect = (wallpaper: Wallpaper) => {
    if (isWallpaperUnlocked(wallpaper, best)) {
      setPreview(wallpaper);
      return;
    }
    Alert.alert(
      `Unlocks at a ${wallpaper.day}-day streak`,
      `Review at least one flashcard a day for ${wallpaper.day} days in a row. Your best so far is ${best}.`,
    );
  };

  const handleDownload = async () => {
    if (!preview || isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      const result = await saveWallpaper(preview);
      if (result === "saved") {
        Alert.alert("Saved", "The wallpaper is in your photo gallery.");
      } else {
        Alert.alert(
          "Permission needed",
          "Allow Mimic to save photos in your phone's settings, then try again.",
        );
      }
    } catch {
      Alert.alert("Could not save", "Something went wrong saving the wallpaper. Please try again.");
    } finally {
      setIsSaving(false);
    }
  };

  const next = nextLockedWallpaper(best);
  const daysToNext = next ? Math.max(next.day - best, 0) : 0;
  const flameColor = streak?.reviewed_today ? "#ff8a3d" : "#777777";

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center px-4 py-3">
        <Pressable
          className="h-10 w-10 items-center justify-center rounded-full bg-[#1a1a1a] active:opacity-80"
          onPress={() => router.back()}
          accessibilityRole="button"
          accessibilityLabel="Back"
        >
          <FontAwesome5 name="arrow-left" size={16} color="#ffffff" />
        </Pressable>
        <Text className="ml-3 text-[20px] font-bold text-white">Rewards</Text>
      </View>

      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
        showsVerticalScrollIndicator={false}
      >
        {/* Streak summary */}
        <View className="rounded-3xl border border-[#262626] bg-[#141414] p-5">
          <View className="flex-row items-center">
            <View
              className="h-16 w-16 items-center justify-center rounded-full"
              style={{ backgroundColor: streak?.reviewed_today ? "#3a2110" : "#222222" }}
            >
              <FontAwesome5 name="fire" size={28} color={flameColor} />
            </View>
            <View className="ml-4 flex-1">
              <View className="flex-row items-end">
                <Text className="text-[44px] font-bold leading-[48px] text-white">
                  {current}
                </Text>
                <Text className="mb-2 ml-2 text-[16px] font-bold text-[#aaaaaa]">
                  day streak
                </Text>
              </View>
              <Text className="mt-1 text-[13px] text-[#888888]">
                {streak?.reviewed_today
                  ? "Today is done. Come back tomorrow."
                  : "Review one card today to keep it going."}
              </Text>
            </View>
          </View>

          <View className="mt-5 flex-row">
            <View className="flex-1 rounded-2xl bg-[#1f1f1f] px-4 py-3">
              <Text className="text-[12px] text-[#888888]">Best streak</Text>
              <Text className="mt-1 text-[18px] font-bold text-white">
                {best} {best === 1 ? "day" : "days"}
              </Text>
            </View>
            <View className="ml-3 flex-1 rounded-2xl bg-[#1f1f1f] px-4 py-3">
              <Text className="text-[12px] text-[#888888]">Unlocked</Text>
              <Text className="mt-1 text-[18px] font-bold text-white">
                {unlockedCount} of {WALLPAPERS.length}
              </Text>
            </View>
          </View>
        </View>

        {/* Next reward */}
        {next ? (
          <Pressable
            className="mt-4 flex-row items-center rounded-3xl border border-[#262626] bg-[#141414] p-4 active:opacity-80"
            onPress={() => handleSelect(next)}
            accessibilityRole="button"
          >
            <View className="overflow-hidden rounded-xl bg-white" style={{ width: 54 }}>
              <Image
                source={next.thumb}
                style={{ width: 54, height: 96, opacity: 0.35 }}
                resizeMode="cover"
              />
              <View className="absolute inset-0 items-center justify-center bg-black/50">
                <FontAwesome5 name="lock" size={16} color="#ffffff" />
              </View>
            </View>
            <View className="ml-4 flex-1">
              <Text className="text-[12px] font-bold uppercase tracking-wide text-[#1DB954]">
                Next reward
              </Text>
              <Text className="mt-1 text-[17px] font-bold text-white">
                Day {next.day} wallpaper
              </Text>
              <View className="mt-3 h-2 overflow-hidden rounded-full bg-[#2a2a2a]">
                <View
                  className="h-full rounded-full bg-[#1DB954]"
                  style={{ width: `${Math.min(best / next.day, 1) * 100}%` }}
                />
              </View>
              <Text className="mt-2 text-[13px] text-[#888888]">
                {daysToNext} more {daysToNext === 1 ? "day" : "days"} in a row
              </Text>
            </View>
          </Pressable>
        ) : (
          <View className="mt-4 items-center rounded-3xl border border-[#1DB954] bg-[#141414] p-5">
            <FontAwesome5 name="trophy" size={22} color="#1DB954" />
            <Text className="mt-2 text-[16px] font-bold text-white">
              Every wallpaper unlocked
            </Text>
          </View>
        )}

        <View className="mb-3 mt-7 flex-row items-end justify-between">
          <Text className="text-[18px] font-bold text-white">Wallpapers</Text>
          <Text className="text-[13px] text-[#888888]">
            Unlock one for each day of your streak
          </Text>
        </View>

        <View className="flex-row flex-wrap" style={{ marginHorizontal: -5 }}>
          {WALLPAPERS.map((wallpaper) => {
            const unlocked = isWallpaperUnlocked(wallpaper, best);
            return (
              <View key={wallpaper.day} style={{ width: "33.333%", padding: 5 }}>
                <Pressable
                  className="overflow-hidden rounded-2xl bg-white active:opacity-80"
                  onPress={() => handleSelect(wallpaper)}
                  accessibilityRole="button"
                  accessibilityLabel={`Day ${wallpaper.day} wallpaper, ${unlocked ? "unlocked" : "locked"}`}
                >
                  <Image
                    source={wallpaper.thumb}
                    style={{ width: "100%", aspectRatio: 9 / 16 }}
                    resizeMode="cover"
                  />
                  {unlocked ? (
                    <View className="absolute bottom-2 right-2 h-8 w-8 items-center justify-center rounded-full bg-[#1DB954]">
                      <FontAwesome5 name="download" size={12} color="#000000" />
                    </View>
                  ) : (
                    <View className="absolute inset-0 items-center justify-center bg-black/80">
                      <FontAwesome5 name="lock" size={18} color="#ffffff" />
                      <Text className="mt-2 text-[12px] font-bold text-white">
                        {wallpaper.day}-day streak
                      </Text>
                    </View>
                  )}
                  <View className="absolute left-2 top-2 rounded-full bg-black/70 px-2 py-1">
                    <Text className="text-[11px] font-bold text-white">
                      Day {wallpaper.day}
                    </Text>
                  </View>
                </Pressable>
              </View>
            );
          })}
        </View>
      </ScrollView>

      <Modal
        animationType="fade"
        transparent
        visible={preview !== null}
        onRequestClose={() => setPreview(null)}
      >
        <View
          className="flex-1 bg-black/95 px-6"
          style={{ paddingTop: insets.top + 12, paddingBottom: insets.bottom + 16 }}
        >
          <View className="mb-3 flex-row items-center justify-between">
            <Text className="text-[18px] font-bold text-white">
              {preview ? `Day ${preview.day}` : ""}
            </Text>
            <Pressable
              className="h-10 w-10 items-center justify-center rounded-full bg-[#1a1a1a] active:opacity-80"
              onPress={() => setPreview(null)}
              accessibilityRole="button"
              accessibilityLabel="Close"
            >
              <FontAwesome5 name="times" size={16} color="#ffffff" />
            </Pressable>
          </View>
          <View className="flex-1 overflow-hidden rounded-3xl bg-white">
            {preview ? (
              <Image
                source={preview.image}
                style={{ flex: 1, width: "100%" }}
                resizeMode="contain"
              />
            ) : null}
          </View>
          <Pressable
            className="mt-4 flex-row items-center justify-center rounded-full bg-[#1DB954] py-4 active:opacity-90"
            disabled={isSaving}
            onPress={handleDownload}
            accessibilityRole="button"
          >
            {isSaving ? (
              <ActivityIndicator color="#000000" />
            ) : (
              <>
                <FontAwesome5 name="download" size={15} color="#000000" />
                <Text className="ml-2 text-[17px] font-bold text-black">
                  Save to photos
                </Text>
              </>
            )}
          </Pressable>
        </View>
      </Modal>

      <StatusBar style="light" />
    </View>
  );
}
