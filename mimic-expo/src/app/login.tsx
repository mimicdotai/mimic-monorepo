import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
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

import { OnboardingProgress } from "../components/onboarding/OnboardingProgress";
import { loginWithSpotify } from "../lib/auth/spotify";
import { setAccessToken } from "../lib/auth/token";

const POINTS: { icon: string; title: string; detail: string }[] = [
  {
    icon: "align-left",
    title: "Read the lyrics",
    detail: "Every line with its translation underneath",
  },
  {
    icon: "hand-pointer",
    title: "Tap any word",
    detail: "See what it means and save it as a card",
  },
  {
    icon: "layer-group",
    title: "Review a little every day",
    detail: "Cards come back right before you forget them",
  },
];

export default function OnboardingScreen() {
  const insets = useSafeAreaInsets();
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  const handleSpotifyLogin = useCallback(async () => {
    if (isLoggingIn) {
      return;
    }

    setIsLoggingIn(true);

    try {
      const result = await loginWithSpotify();

      if (result.type === "success") {
        await setAccessToken(result.accessToken);
        // Home sends first-time users on to the language and starter-playlist steps.
        router.replace("/");
        return;
      }

      if (result.type === "error") {
        const notInvited = /not registered for this application/i.test(result.message);
        Alert.alert(
          notInvited ? "This Spotify account doesn't have access yet" : "Login failed",
          notInvited
            ? "Mimic is still in testing and this Spotify account hasn't been added to the tester list. Ask for the email on your Spotify account to be added, then try again."
            : result.message,
        );
      }
    } finally {
      setIsLoggingIn(false);
    }
  }, [isLoggingIn]);

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
    >
      <ScrollView
        className="flex-1"
        contentContainerClassName="px-6 pb-4 pt-6"
        showsVerticalScrollIndicator={false}
      >
        <OnboardingProgress step={1} />

        <View className="mt-6 flex-row items-center">
          <Image
            source={require("../../assets/mimic-icon-foreground.png")}
            className="h-14 w-14 border border-[#333333]"
            resizeMode="contain"
            accessibilityLabel="Mimic logo"
          />
          <Text className="ml-4 text-[34px] font-bold text-white">Mimic</Text>
        </View>

        <Text className="mt-6 text-[28px] font-bold leading-9 text-white">
          Learn a language from the{" "}
          <Text className="text-[#1DB954]">songs you love</Text>
        </Text>

        {/* The explorer setting out: the first of the reward illustrations. */}
        <View className="mt-6 h-[190px] overflow-hidden bg-white">
          <Image
            source={require("../../assets/wallpapers/day-01.png")}
            style={{ width: "100%", height: 380, marginTop: -150 }}
            resizeMode="cover"
            accessibilityLabel="An explorer with headphones reading a map"
          />
        </View>

        <View className="mt-6">
          {POINTS.map((point) => (
            <View key={point.title} className="mb-4 flex-row items-center">
              <View className="h-11 w-11 items-center justify-center border border-white">
                <FontAwesome5 name={point.icon} size={16} color="#ffffff" />
              </View>
              <View className="ml-4 flex-1">
                <Text className="text-[16px] font-bold text-white">{point.title}</Text>
                <Text className="mt-0.5 text-[14px] text-[#888888]">{point.detail}</Text>
              </View>
            </View>
          ))}
        </View>
      </ScrollView>

      <View className="px-6 pb-6 pt-2">
        <Pressable
          className="flex-row items-center justify-center bg-[#1DB954] py-4 active:opacity-90 disabled:opacity-60"
          disabled={isLoggingIn}
          onPress={handleSpotifyLogin}
          accessibilityRole="button"
        >
          {isLoggingIn ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <>
              <Text className="mr-3 text-[18px] font-bold text-black">
                Continue with Spotify
              </Text>
              <FontAwesome5 name="spotify" size={20} color="#000000" />
            </>
          )}
        </Pressable>
        <Text className="mt-3 text-center text-[12px] leading-4 text-[#777777]">
          Mimic reads your playlists to find songs to learn from. It is not affiliated
          with Spotify.
        </Text>
      </View>

      <StatusBar style="light" />
    </View>
  );
}
