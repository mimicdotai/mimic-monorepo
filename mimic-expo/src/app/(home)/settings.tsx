import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ApiError } from "../../lib/api/client";
import { syncLyrics } from "../../lib/api/lyrics";
import { syncPlaylists } from "../../lib/api/playlists";
import { clearAccessToken } from "../../lib/auth/token";

export default function SettingsScreen() {
  const insets = useSafeAreaInsets();
  const [isSyncing, setIsSyncing] = useState(false);

  const handleSync = useCallback(async () => {
    if (isSyncing) {
      return;
    }

    setIsSyncing(true);

    try {
      const playlists = await syncPlaylists();
      const lyrics = await syncLyrics();

      Alert.alert(
        "Sync complete",
        [
          `${playlists.playlists_synced} playlists synced`,
          `${playlists.tracks_synced} tracks synced`,
          `${lyrics.lyrics_found} lyrics found`,
          lyrics.lyrics_missing > 0
            ? `${lyrics.lyrics_missing} lyrics missing`
            : null,
        ]
          .filter(Boolean)
          .join("\n"),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/");
        return;
      }

      Alert.alert("Sync failed", "Could not sync your library. Please try again.");
    } finally {
      setIsSyncing(false);
    }
  }, [isSyncing]);

  const handleLogout = useCallback(async () => {
    await clearAccessToken();
    router.replace("/");
  }, []);

  return (
    <View
      className="flex-1 bg-black px-6"
      style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
    >
      <Text className="pt-8 text-[28px] font-bold text-white">Settings</Text>

      <Pressable
        className="mt-8 items-center border border-[#333333] py-4 active:opacity-80 disabled:opacity-60"
        disabled={isSyncing}
        onPress={handleSync}
      >
        {isSyncing ? (
          <ActivityIndicator color="#ffffff" />
        ) : (
          <Text className="text-[16px] font-bold text-white">
            Sync library
          </Text>
        )}
      </Pressable>

      <Pressable
        className="mt-4 items-center border border-[#333333] py-4 active:opacity-80"
        onPress={handleLogout}
      >
        <Text className="text-[16px] font-bold text-white">Log out</Text>
      </Pressable>

      <StatusBar style="light" />
    </View>
  );
}
