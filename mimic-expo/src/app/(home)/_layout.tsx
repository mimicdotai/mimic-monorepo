import { router, Tabs } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";

import { HomeTabBar } from "../../components/home/HomeTabBar";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";
import { ApiError } from "../../lib/api/client";
import { getAccessToken } from "../../lib/auth/token";

export default function HomeLayout() {
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function guard() {
      const token = await getAccessToken();

      if (!token) {
        router.replace("/login");
        return;
      }

      try {
        const preference = await fetchLanguagePreference();

        if (!preference.language) {
          router.replace("/language");
          return;
        }
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }

        // A network hiccup is no reason to send a signed-in user back through onboarding.
      }

      if (!cancelled) {
        setIsReady(true);
      }
    }

    guard();

    return () => {
      cancelled = true;
    };
  }, []);

  if (!isReady) {
    return (
      <View className="flex-1 items-center justify-center bg-black">
        <ActivityIndicator color="#ffffff" size="large" />
      </View>
    );
  }

  return (
    <Tabs
      tabBar={(props) => <HomeTabBar {...props} />}
      screenOptions={{
        headerShown: false,
        sceneStyle: { backgroundColor: "#000000" },
      }}
    >
      <Tabs.Screen name="index" options={{ title: "Home" }} />
      <Tabs.Screen name="vocabulary" options={{ title: "Vocabulary" }} />
      <Tabs.Screen name="dictionary" options={{ title: "Dictionary" }} />
      <Tabs.Screen name="settings" options={{ title: "Settings" }} />
    </Tabs>
  );
}
