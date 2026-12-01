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

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center px-4 py-3">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-80"
          onPress={() => router.back()}
          accessibilityRole="button"
          accessibilityLabel="Back"
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>
        <Text className="ml-2 text-[18px] font-bold text-white">Rewards</Text>
      </View>

      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
        showsVerticalScrollIndicator={false}
      >
        <View className="flex-row items-center border border-[#333333] px-4 py-4">
          <FontAwesome5
            name="fire"
            size={22}
            color={streak?.reviewed_today ? "#ff8a3d" : "#ffffff"}
          />
          <View className="ml-4 flex-1">
            <Text className="text-[20px] font-bold text-white">
              {current}-day streak
            </Text>
            <Text className="mt-1 text-[14px] text-[#888888]">
              Best {best} · {unlockedCount} of {WALLPAPERS.length} wallpapers unlocked
            </Text>
          </View>
        </View>

        <Text className="mb-4 mt-4 text-[14px] leading-5 text-[#888888]">
          Review at least one flashcard a day. Each wallpaper unlocks when your streak
          reaches the number hidden in its picture, and stays unlocked.
        </Text>

        <View className="flex-row flex-wrap justify-between">
          {WALLPAPERS.map((wallpaper) => {
            const unlocked = isWallpaperUnlocked(wallpaper, best);
            return (
              <Pressable
                key={wallpaper.day}
                className="mb-4 w-[48%] active:opacity-80"
                onPress={() => handleSelect(wallpaper)}
                accessibilityRole="button"
                accessibilityLabel={`Day ${wallpaper.day} wallpaper, ${unlocked ? "unlocked" : "locked"}`}
              >
                <View className="overflow-hidden border border-[#333333]">
                  <Image
                    source={wallpaper.thumb}
                    style={{ width: "100%", aspectRatio: 9 / 16, opacity: unlocked ? 1 : 0.25 }}
                    resizeMode="cover"
                  />
                  {unlocked ? null : (
                    <View className="absolute inset-0 items-center justify-center">
                      <FontAwesome5 name="lock" size={22} color="#ffffff" />
                    </View>
                  )}
                </View>
                <Text className="mt-2 text-[14px] font-bold text-white">
                  Day {wallpaper.day}
                </Text>
                <Text className="text-[12px] text-[#888888]">
                  {unlocked ? "Tap to download" : `${wallpaper.day}-day streak`}
                </Text>
              </Pressable>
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
          {preview ? (
            <Image
              source={preview.image}
              style={{ flex: 1, width: "100%" }}
              resizeMode="contain"
            />
          ) : null}
          <Pressable
            className="mt-4 flex-row items-center justify-center bg-[#1DB954] py-4 active:opacity-90"
            disabled={isSaving}
            onPress={handleDownload}
            accessibilityRole="button"
          >
            {isSaving ? (
              <ActivityIndicator color="#000000" />
            ) : (
              <>
                <FontAwesome5 name="download" size={15} color="#000000" />
                <Text className="ml-2 text-[17px] font-bold text-black">Download</Text>
              </>
            )}
          </Pressable>
          <Pressable
            className="mt-2 items-center py-4 active:opacity-70"
            onPress={() => setPreview(null)}
            accessibilityRole="button"
          >
            <Text className="text-[16px] font-bold text-[#888888]">Close</Text>
          </Pressable>
        </View>
      </Modal>

      <StatusBar style="light" />
    </View>
  );
}
