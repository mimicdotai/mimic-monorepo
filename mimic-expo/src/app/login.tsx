import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import { ActivityIndicator, Alert, Image, Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { loginWithSpotify } from "../lib/auth/spotify";
import { setAccessToken } from "../lib/auth/token";

const STEPS = ["login", "Pick language", "Notifications", "Start learning"];

function StepTimeline() {
  return (
    <View className="mt-10 px-10">
      {STEPS.map((step, index) => (
        <View key={step} className="flex-row">
          <View className="items-center mr-4">
            <View className="h-[18px] w-[18px] rounded-full border-2 border-white" />
            {index < STEPS.length - 1 ? (
              <View
                style={{
                  height: 40,
                  marginVertical: 4,
                  borderLeftWidth: 1.5,
                  borderStyle: "dashed",
                  borderColor: "#ffffff",
                }}
              />
            ) : null}
          </View>
          <Text className="pt-0.5 text-[17px] font-bold leading-5 text-white">
            {step}
          </Text>
        </View>
      ))}
    </View>
  );
}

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
        Alert.alert("Login failed", result.message);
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
      <View className="flex-1 items-center pt-16">
        <Image
          source={require("../../assets/mimic-logo.png")}
          className="h-28 w-28"
          resizeMode="contain"
          accessibilityLabel="Mimic logo"
        />
        <StepTimeline />
      </View>

      <View className="px-6 pb-6">
        <Pressable
          className="flex-row items-center justify-center gap-2 rounded-none bg-[#1DB954] py-4 active:opacity-90 disabled:opacity-60"
          disabled={isLoggingIn}
          onPress={handleSpotifyLogin}
        >
          {isLoggingIn ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <>
              <Text className="text-[17px] font-bold text-black">
                Login with Spotify
              </Text>
              <FontAwesome5 name="spotify" size={20} color="#000000" />
            </>
          )}
        </Pressable>
      </View>

      <StatusBar style="light" />
    </View>
  );
}
