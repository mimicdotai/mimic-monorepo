import { FontAwesome5 } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useMusicService } from "../lib/music/service";
import { OnboardingProgress } from "../components/onboarding/OnboardingProgress";
import { ApiError } from "../lib/api/client";
import { setSelectedPlaylistId } from "../lib/onboarding/preferences";
import {
  fetchPlaylists,
  fetchStarterPlaylist,
  saveStarterPlaylist,
  type StarterPlaylist,
} from "../lib/api/playlists";

function goHome() {
  router.replace("/(home)");
}

function describe(playlist: StarterPlaylist): string {
  const description = playlist.description?.trim();
  if (description) {
    return description;
  }
  const count = playlist.track_count;
  return count
    ? `${count} songs picked for first-time learners: clear vocals, everyday vocabulary.`
    : "Songs picked for first-time learners: clear vocals, everyday vocabulary.";
}

/** Onboarding step after picking a language: offer one playlist to start with. */
export default function StarterPlaylistScreen() {
  const insets = useSafeAreaInsets();
  const onSpotify = useMusicService() === "spotify";
  const params = useLocalSearchParams<{ onboarding?: string; manual?: string }>();
  const isOnboarding = params.onboarding === "1";
  // Opened by hand from Settings: say so when there is nothing to offer, instead of
  // silently leaving.
  const isManual = params.manual === "1";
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
        } else if (isManual) {
          Alert.alert(
            "No starter playlist yet",
            "There is no starter playlist for the language you are studying. Switch language in Settings to see another one.",
          );
          router.back();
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
        if (isManual) {
          Alert.alert("Could not load", "The starter playlist could not be loaded. Please try again.");
          router.back();
          return;
        }
        goHome();
      });

    return () => {
      cancelled = true;
    };
  }, [isManual]);

  const handleSave = useCallback(async () => {
    if (isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      await saveStarterPlaylist();
      // Home opens on the playlist that was just followed.
      const followed = (await fetchPlaylists().catch(() => [])).find(
        (item) => item.spotify_id === playlist?.spotify_id,
      );
      if (followed) {
        await setSelectedPlaylistId(followed.id);
      }
      goHome();
    } catch (error) {
      const needsPermission = error instanceof ApiError && error.status === 403;
      Alert.alert(
        "Could not follow the playlist",
        needsPermission
          ? "Spotify needs your permission to save playlists. Log out and log in again, then try once more."
          : "Something went wrong. You can try again or skip for now.",
      );
    } finally {
      setIsSaving(false);
    }
  }, [isSaving, playlist?.spotify_id]);

  if (!playlist) {
    return (
      <View className="flex-1 items-center justify-center bg-black">
        <ActivityIndicator color="#ffffff" size="large" />
        <StatusBar style="light" />
      </View>
    );
  }

  const tracks = playlist.tracks ?? [];

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
    >
      <ScrollView
        className="flex-1 px-5"
        contentContainerClassName="pb-4 pt-6"
        showsVerticalScrollIndicator={false}
      >
        {/* The same screen is offered later when switching language; steps only show at sign-up. */}
        {isOnboarding ? <OnboardingProgress step={3} /> : null}
        <Text
          className={`text-[28px] font-bold leading-9 text-white ${isOnboarding ? "mt-6" : ""}`}
        >
          Start with this playlist
        </Text>
        <Text className="mt-2 text-[16px] leading-6 text-[#888888]">
          {onSpotify ? "Follow it on Spotify. " : ""}Mimic turns these songs into your first
          flashcards.
        </Text>

        <View className="mt-6 flex-row border border-white p-4">
          {playlist.image_url ? (
            <Image
              source={{ uri: playlist.image_url }}
              className="h-[84px] w-[84px] rounded-sm"
              resizeMode="cover"
              accessibilityLabel={`${playlist.name ?? "Playlist"} cover`}
            />
          ) : (
            <View className="h-[84px] w-[84px] items-center justify-center rounded-sm bg-[#222222]">
              <FontAwesome5 name="music" size={24} color="#888888" />
            </View>
          )}
          <View className="ml-4 flex-1">
            <Text className="text-[18px] font-bold text-white" numberOfLines={2}>
              {playlist.name}
            </Text>
            <Text className="mt-1 text-[14px] leading-5 text-[#cccccc]" numberOfLines={3}>
              {describe(playlist)}
            </Text>
            {playlist.saves != null ? (
              <View className="mt-2 flex-row items-center">
                <FontAwesome5 name="spotify" size={14} color="#1DB954" />
                <Text className="ml-2 text-[13px] font-bold text-[#888888]">
                  {playlist.saves.toLocaleString("en-US")} followers
                </Text>
              </View>
            ) : null}
          </View>
        </View>

        <View className="mt-3">
          {tracks.map((track, index) => (
            <View key={`${track.name}-${index}`} className="flex-row items-center py-2.5">
              {track.image_url ? (
                <Image
                  source={{ uri: track.image_url }}
                  className="h-12 w-12 rounded-sm"
                  resizeMode="cover"
                />
              ) : (
                <View className="h-12 w-12 rounded-sm border border-[#333333] bg-[#161616]" />
              )}
              <View className="ml-4 flex-1">
                <Text className="text-[16px] text-white" numberOfLines={1}>
                  {track.name}
                </Text>
                <Text className="text-[13px] text-[#888888]" numberOfLines={1}>
                  {track.artists.join(", ")}
                </Text>
              </View>
            </View>
          ))}
        </View>
      </ScrollView>

      <View className="px-5 pb-4">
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
              <Text className="mr-3 text-[18px] font-bold text-black">
                {onSpotify ? "Follow on Spotify" : "Add this playlist"}
              </Text>
              {onSpotify ? <FontAwesome5 name="spotify" size={20} color="#000000" /> : null}
            </>
          )}
        </Pressable>
        <View className="my-3 flex-row items-center">
          <View className="h-px flex-1 bg-[#333333]" />
          <Text className="mx-3 text-[13px] font-bold text-[#888888]">or</Text>
          <View className="h-px flex-1 bg-[#333333]" />
        </View>
        <Pressable
          className="items-center border border-white py-4 active:opacity-80"
          disabled={isSaving}
          onPress={() =>
            router.push({
              pathname: "/generate-playlist",
              params: isOnboarding ? { onboarding: "1" } : {},
            })
          }
          accessibilityRole="button"
        >
          <Text className="text-[18px] font-bold text-white">Generate a playlist for me</Text>
        </Pressable>
        <Text className="mt-2 text-center text-[13px] leading-5 text-[#888888]">
          Pick the music you like and your level. Mimic builds the playlist.
        </Text>
        <Pressable
          className="mt-1 items-center py-4 active:opacity-70"
          disabled={isSaving}
          onPress={goHome}
          accessibilityRole="button"
        >
          <Text className="text-[15px] font-bold text-[#888888]">Skip for now</Text>
        </Pressable>
      </View>

      <StatusBar style="light" />
    </View>
  );
}
