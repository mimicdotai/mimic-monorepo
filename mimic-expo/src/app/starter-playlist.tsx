import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Alert, Image, Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ApiError } from "../lib/api/client";
import {
  fetchStarterPlaylist,
  saveStarterPlaylist,
  type StarterPlaylist,
} from "../lib/api/playlists";

function goHome() {
  router.replace("/(home)");
}

function subtitle(playlist: StarterPlaylist): string {
  const description = playlist.description?.trim();
  if (description) {
    return description;
  }
  const count = playlist.track_count;
  return count ? `${count} songs hand picked for first-time learners` : "Hand picked for first-time learners";
}

/** Onboarding step after picking a language: offer one playlist to start with. */
export default function StarterPlaylistScreen() {
  const insets = useSafeAreaInsets();
  const [playlist, setPlaylist] = useState<StarterPlaylist | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;

    fetchStarterPlaylist()
      .then((data) => {
        if (cancelled) {
          return;
        }
        if (data.available) {
          setPlaylist(data);
        } else {
          // Nothing to suggest for this language: carry on to the app.
          goHome();
        }
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }
        goHome();
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const handleSave = useCallback(async () => {
    if (isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      await saveStarterPlaylist();
      goHome();
    } catch (error) {
      const needsPermission = error instanceof ApiError && error.status === 403;
      Alert.alert(
        "Could not save the playlist",
        needsPermission
          ? "Spotify needs your permission to save playlists. Log out and log in again, then try once more."
          : "Something went wrong. You can try again or skip for now.",
      );
    } finally {
      setIsSaving(false);
    }
  }, [isSaving]);

  if (!playlist) {
    return (
      <View className="flex-1 items-center justify-center bg-black">
        <ActivityIndicator color="#ffffff" size="large" />
        <StatusBar style="light" />
      </View>
    );
  }

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
    >
      <View className="flex-1 px-6 pt-8">
        <Text className="text-[28px] font-bold text-white">Start with this playlist</Text>
        <Text className="mt-2 text-[17px] text-[#888888]">
          Don&apos;t know where to start? We really love these songs, check them out!
        </Text>

        <View className="mt-8 border border-[#333333] p-4">
          <View className="flex-row items-center">
            {playlist.image_url ? (
              <Image
                source={{ uri: playlist.image_url }}
                className="h-20 w-20"
                resizeMode="cover"
                accessibilityLabel={`${playlist.name ?? "Playlist"} cover`}
              />
            ) : (
              <View className="h-20 w-20 items-center justify-center bg-[#222222]">
                <FontAwesome5 name="music" size={24} color="#888888" />
              </View>
            )}
            <View className="ml-4 flex-1">
              <Text className="text-[19px] font-bold text-white" numberOfLines={2}>
                {playlist.name}
              </Text>
              <Text className="mt-1 text-[15px] text-[#888888]" numberOfLines={3}>
                {subtitle(playlist)}
              </Text>
            </View>
          </View>

          {playlist.saves != null ? (
            <View className="mt-4 flex-row items-center">
              <FontAwesome5 name="spotify" brand size={18} color="#1DB954" />
              <Text className="ml-2 text-[15px] text-[#888888]">
                {playlist.saves.toLocaleString("en-US")} Saves
              </Text>
            </View>
          ) : null}
        </View>
      </View>

      <View className="px-6 pb-6">
        <Pressable
          className="flex-row items-center justify-center bg-[#1DB954] py-4 active:opacity-90"
          disabled={isSaving}
          onPress={handleSave}
          accessibilityRole="button"
        >
          {isSaving ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <>
              <FontAwesome5 name="plus" size={16} color="#000000" />
              <Text className="ml-2 text-[17px] font-bold text-black">Save it now</Text>
            </>
          )}
        </Pressable>
        <Pressable
          className="mt-2 items-center py-4 active:opacity-70"
          disabled={isSaving}
          onPress={goHome}
          accessibilityRole="button"
        >
          <Text className="text-[16px] font-bold text-[#888888]">Skip for now</Text>
        </Pressable>
      </View>

      <StatusBar style="light" />
    </View>
  );
}
