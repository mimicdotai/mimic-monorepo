import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Linking,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ApiError } from "../../lib/api/client";
import { fetchReviewStreak } from "../../lib/api/flashcards";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import { fetchLanguages, type SupportedLanguage } from "../../lib/api/languages";
import { syncLyrics } from "../../lib/api/lyrics";
import { syncPlaylists } from "../../lib/api/playlists";
import { fetchCurrentUser, type User } from "../../lib/api/user";
import { musicServiceBadge, useMusicService } from "../../lib/music/service";
import { clearAccessToken } from "../../lib/auth/token";
import { API_BASE_URL } from "../../lib/config";

const STORE_URL = "market://details?id=com.mimic.learn";
const STORE_WEB_URL = "https://play.google.com/store/apps/details?id=com.mimic.learn";

function MenuRow({
  icon,
  label,
  onPress,
  showChevron = true,
  busy = false,
}: {
  icon: string;
  label: string;
  onPress: () => void;
  showChevron?: boolean;
  busy?: boolean;
}) {
  return (
    <Pressable
      className="mb-3 flex-row items-center border border-white px-4 py-4 active:opacity-70"
      onPress={onPress}
      disabled={busy}
      accessibilityRole="button"
    >
      <View className="w-7 items-center">
        <FontAwesome5 name={icon} size={17} color="#ffffff" />
      </View>
      <Text className="ml-3 flex-1 text-[17px] font-bold text-white">{label}</Text>
      {busy ? (
        <ActivityIndicator color="#ffffff" size="small" />
      ) : showChevron ? (
        <FontAwesome5 name="chevron-right" size={13} color="#ffffff" />
      ) : null}
    </Pressable>
  );
}

export default function SettingsScreen() {
  const insets = useSafeAreaInsets();
  const musicService = useMusicService();
  const studyLanguage = useStudyLanguage();
  const [user, setUser] = useState<User | null>(null);
  const [languages, setLanguages] = useState<SupportedLanguage[]>([]);
  const [streakDays, setStreakDays] = useState(0);
  const [reviewedToday, setReviewedToday] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      fetchCurrentUser()
        .then((data) => !cancelled && setUser(data))
        .catch(() => {});
      fetchLanguages()
        .then((data) => !cancelled && setLanguages(data))
        .catch(() => {});
      fetchReviewStreak()
        .then((data) => {
          if (!cancelled) {
            setStreakDays(data.current_streak);
            setReviewedToday(data.reviewed_today);
          }
        })
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, []),
  );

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
          lyrics.lyrics_missing > 0 ? `${lyrics.lyrics_missing} lyrics missing` : null,
        ]
          .filter(Boolean)
          .join("\n"),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }
      Alert.alert("Sync failed", "Could not sync your library. Please try again.");
    } finally {
      setIsSyncing(false);
    }
  }, [isSyncing]);

  const handleSignOut = useCallback(async () => {
    await clearAccessToken();
    // Leave every screen of the signed-in app behind, so Back cannot return to it.
    if (router.canDismiss()) {
      router.dismissAll();
    }
    router.replace("/login");
  }, []);

  const handleRate = useCallback(() => {
    Linking.openURL(STORE_URL).catch(() => Linking.openURL(STORE_WEB_URL).catch(() => {}));
  }, []);

  const flagUrl = languages.find((language) => language.code === studyLanguage)?.flag_url;

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      {/* The same top row as Home: grey frames, the flame lit once today's review is done. */}
      <View className="flex-row items-center px-4 pt-4">
        <View className="mr-2 flex-1 flex-row items-center border border-[#333333] px-3 py-2">
          <Text className="mr-2 flex-1 text-[15px] font-bold text-white" numberOfLines={1}>
            {user?.display_name ?? "Username"}
          </Text>
          <FontAwesome5 name={musicServiceBadge(musicService).icon} size={16} color="#1DB954" />
        </View>
        <Pressable
          className="mr-2 flex-row items-center border border-[#333333] px-3 py-2 active:opacity-70"
          onPress={() => router.push("/settings/languages")}
          accessibilityRole="button"
          accessibilityLabel="Change language"
        >
          {flagUrl ? (
            <Image source={{ uri: flagUrl }} className="mr-2 h-4 w-5" resizeMode="cover" />
          ) : null}
          <Text className="mr-1 text-[14px] font-bold text-white">
            {(studyLanguage ?? "—").toUpperCase()}
          </Text>
          <FontAwesome5 name="chevron-down" size={12} color="#ffffff" />
        </Pressable>
        <Pressable
          className="flex-row items-center border border-[#333333] px-3 py-2 active:opacity-70"
          onPress={() => router.push("/rewards")}
          accessibilityRole="button"
          accessibilityLabel={`${streakDays} day streak, rewards`}
        >
          <FontAwesome5 name="fire" size={14} color={reviewedToday ? "#ff8a3d" : "#ffffff"} />
          <Text className="ml-1 text-[14px] font-bold text-white">{streakDays}</Text>
          <Text className="ml-2 text-[14px] text-[#888888]">Reward</Text>
        </Pressable>
      </View>

      <ScrollView
        className="flex-1 px-4"
        contentContainerClassName="pb-6 pt-5"
        showsVerticalScrollIndicator={false}
      >
        <MenuRow icon="globe" label="Languages" onPress={() => router.push("/settings/languages")} />
        <MenuRow
          icon="layer-group"
          label="Flash cards"
          onPress={() => router.push("/settings/flashcards")}
        />
        {/* The same suggestion the app makes after picking a language, findable any time. */}
        <MenuRow
          icon="music"
          label="Starter playlist"
          onPress={() => router.push({ pathname: "/starter-playlist", params: { manual: "1" } })}
        />
        <MenuRow icon="sync-alt" label="Sync library" onPress={handleSync} busy={isSyncing} showChevron={false} />
        <MenuRow icon="question-circle" label="Tutorial" onPress={() => router.push("/tutorial")} />
        <MenuRow
          icon="paper-plane"
          label="Share feedback"
          onPress={() => router.push("/settings/feedback")}
        />
        <MenuRow icon="star" label="Rate the app" onPress={handleRate} showChevron={false} />
        {/* Where lyrics and meanings come from, and how a rights holder can reach us. */}
        <MenuRow
          icon="copyright"
          label="Credits and copyright"
          onPress={() => Linking.openURL(`${API_BASE_URL}/copyright`).catch(() => {})}
          showChevron={false}
        />

        <Pressable
          className="mt-5 items-center border border-[#b0555d] py-4 active:opacity-70"
          onPress={() => router.push("/settings/delete-account")}
          accessibilityRole="button"
        >
          <Text className="text-[17px] font-bold text-[#b0555d]">Delete my account</Text>
        </Pressable>
        <Pressable
          className="mt-3 flex-row items-center justify-center bg-[#b0555d] py-4 active:opacity-80"
          onPress={handleSignOut}
          accessibilityRole="button"
        >
          <FontAwesome5 name="sign-out-alt" size={15} color="#ffffff" />
          <Text className="ml-2 text-[17px] font-bold text-white">Sign out</Text>
        </Pressable>
      </ScrollView>

      <StatusBar style="light" />
    </View>
  );
}
