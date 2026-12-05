import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useRef, useState } from "react";
import { ActivityIndicator, Alert, Image, Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { fetchReviewStreak, type ReviewStreak } from "../lib/api/flashcards";
import { fetchCurrentUser, type User } from "../lib/api/user";
import { musicServiceBadge, useMusicService } from "../lib/music/service";
import {
  isWallpaperUnlocked,
  rewardDays,
  saveWallpaper,
  WALLPAPERS,
} from "../lib/rewards/wallpapers";

/**
 * One wallpaper at a time, stepped through with the arrows. The user earns one for every
 * day they open the app, and an earned one can be saved to the phone.
 */
export default function RewardsScreen() {
  const insets = useSafeAreaInsets();
  const musicService = useMusicService();
  const [streak, setStreak] = useState<ReviewStreak | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [index, setIndex] = useState(0);
  const [isSaving, setIsSaving] = useState(false);
  const hasJumped = useRef(false);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      fetchCurrentUser()
        .then((data) => !cancelled && setUser(data))
        .catch(() => {});
      fetchReviewStreak()
        .then((data) => {
          if (cancelled) {
            return;
          }
          setStreak(data);
          if (!hasJumped.current) {
            // Open on the newest wallpaper the user has earned.
            hasJumped.current = true;
            const earned = rewardDays(data);
            let latest = 0;
            WALLPAPERS.forEach((wallpaper, position) => {
              if (isWallpaperUnlocked(wallpaper, earned)) {
                latest = position;
              }
            });
            setIndex(latest);
          }
        })
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, []),
  );

  const current = streak?.current_streak ?? 0;
  const best = rewardDays(streak);
  const wallpaper = WALLPAPERS[index];
  const unlocked = isWallpaperUnlocked(wallpaper, best);
  const daysLeft = Math.max(wallpaper.day - best, 0);

  const step = (delta: number) =>
    setIndex((value) => Math.min(Math.max(value + delta, 0), WALLPAPERS.length - 1));

  const handleDownload = async () => {
    if (!unlocked || isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      const result = await saveWallpaper(wallpaper);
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

  const arrow = (direction: -1 | 1) => {
    const atEnd = direction === -1 ? index === 0 : index === WALLPAPERS.length - 1;
    return (
      <Pressable
        className={`h-[52px] w-[60px] items-center justify-center border border-white active:opacity-70 ${
          atEnd ? "opacity-30" : ""
        }`}
        disabled={atEnd}
        onPress={() => step(direction)}
        accessibilityRole="button"
        accessibilityLabel={direction === -1 ? "Previous wallpaper" : "Next wallpaper"}
      >
        <FontAwesome5
          name={direction === -1 ? "chevron-left" : "chevron-right"}
          size={14}
          color="#ffffff"
        />
      </Pressable>
    );
  };

  return (
    <View
      className="flex-1 bg-black px-4"
      style={{ paddingTop: insets.top + 12, paddingBottom: insets.bottom + 12 }}
    >
      <View className="flex-row items-center">
        <View className="mr-2 flex-1 flex-row items-center justify-between border border-white px-3 py-2">
          <Text className="flex-1 text-[15px] font-bold text-[#1DB954]" numberOfLines={1}>
            {user?.display_name ?? "Username"}
          </Text>
          <FontAwesome5 name={musicServiceBadge(musicService).icon} size={18} color="#1DB954" />
        </View>
        <View
          className="flex-row items-center border border-white px-3 py-2"
          accessibilityLabel={`${current} day streak`}
        >
          <Text className="mr-2 text-[14px] font-bold text-white">{current}</Text>
          <FontAwesome5
            name="fire"
            size={14}
            color={streak?.reviewed_today ? "#ff8a3d" : "#ffffff"}
          />
          <Text className="ml-2 text-[13px] font-bold text-white">Reward</Text>
        </View>
      </View>

      {streak?.freeze_available !== undefined ? (
        <View className="mt-3 flex-row items-center">
          <FontAwesome5
            name="snowflake"
            size={13}
            color={streak.freeze_available ? "#7cc7ff" : "#666666"}
          />
          <Text className="ml-2 flex-1 text-[13px] text-[#aaaaaa]">
            {streak.freeze_available
              ? "Streak freeze ready: one missed day this week won't break your streak."
              : "Streak freeze used. It comes back a week after the day it saved."}
          </Text>
        </View>
      ) : null}

      <View className="mt-3 flex-1 bg-white">
        <Image
          source={wallpaper.image}
          style={{ flex: 1, width: "100%", opacity: unlocked ? 1 : 0.1 }}
          // A locked picture is blurred as well as dimmed: a hint of a shape, no detail.
          blurRadius={unlocked ? 0 : 25}
          resizeMode="contain"
          accessibilityLabel={`Day ${wallpaper.day} wallpaper`}
        />
        {unlocked ? null : (
          <View className="absolute inset-0 items-center justify-center bg-black/[0.93] px-8">
            <FontAwesome5 name="lock" size={30} color="#ffffff" />
            <Text className="mt-4 text-center text-[20px] font-bold text-white">
              Unlocks on day {wallpaper.day}
            </Text>
            <Text className="mt-2 text-center text-[14px] text-[#aaaaaa]">
              Open Mimic on {daysLeft} more {daysLeft === 1 ? "day" : "days"}. You get a new
              wallpaper every day you come back.
            </Text>
          </View>
        )}
        <View className="absolute left-3 top-3 bg-black px-2.5 py-1">
          <Text className="text-[12px] font-bold text-white">
            Day {wallpaper.day} · {index + 1}/{WALLPAPERS.length}
          </Text>
        </View>
      </View>

      <View className="mt-3 flex-row items-center">
        {arrow(-1)}
        <Pressable
          className={`mx-3 h-[52px] flex-1 flex-row items-center justify-center border border-white active:opacity-70 ${
            unlocked ? "" : "opacity-40"
          }`}
          disabled={!unlocked || isSaving}
          onPress={handleDownload}
          accessibilityRole="button"
          accessibilityState={{ disabled: !unlocked }}
        >
          {isSaving ? (
            <ActivityIndicator color="#ffffff" />
          ) : (
            <>
              <FontAwesome5 name={unlocked ? "download" : "lock"} size={15} color="#ffffff" />
              <Text className="ml-3 text-[18px] font-bold text-white">
                {unlocked ? "Download" : "Locked"}
              </Text>
            </>
          )}
        </Pressable>
        {arrow(1)}
      </View>

      <Pressable
        className="mt-3 h-[52px] flex-row items-center justify-center border border-white active:opacity-70"
        onPress={() => router.navigate("/")}
        accessibilityRole="button"
      >
        <FontAwesome5 name="home" size={16} color="#ffffff" />
        <Text className="ml-3 text-[18px] font-bold text-white">Home</Text>
      </Pressable>

      <StatusBar style="light" />
    </View>
  );
}
