import { router } from "expo-router";
import { useEffect } from "react";
import { View } from "react-native";

/**
 * Spotify sign-in ends by opening `<scheme>://auth/callback`. The login screen reads the
 * result itself; this route only exists so the link does not land on a "not found" page.
 */
export default function AuthCallbackScreen() {
  useEffect(() => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/");
    }
  }, []);

  return <View className="flex-1 bg-black" />;
}
