import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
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

import { OnboardingProgress } from "../components/onboarding/OnboardingProgress";
import {
  type AuthResult,
  fetchExtraSignIns,
  loginWithApple,
  loginWithGoogle,
  loginWithSpotify,
} from "../lib/auth/spotify";
import { resetAppleMusicPlayer } from "../lib/appleMusic/player";
import { clearWordWidget } from "../lib/widget/wordOfTheDay";
import { clearCardsWidget } from "../lib/widget/cardsLeft";
import { setAccessToken } from "../lib/auth/token";
import { type MusicService, setMusicService } from "../lib/music/service";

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

type Provider = "spotify" | "google" | "apple";

const SIGN_INS: Record<
  Provider,
  { label: string; icon: string; service: MusicService; login: () => Promise<AuthResult> }
> = {
  spotify: {
    label: "Continue with Spotify",
    icon: "spotify",
    service: "spotify",
    login: loginWithSpotify,
  },
  google: {
    label: "Continue with YouTube Music",
    icon: "youtube",
    service: "youtube_music",
    login: loginWithGoogle,
  },
  apple: {
    label: "Continue with Apple Music",
    icon: "apple",
    service: "apple_music",
    login: loginWithApple,
  },
};

export default function OnboardingScreen() {
  const insets = useSafeAreaInsets();
  // Which sign-in is in progress, so only that button shows a spinner.
  const [loggingInWith, setLoggingInWith] = useState<Provider | null>(null);
  const [extraSignIns, setExtraSignIns] = useState({ apple: false, google: false });
  const isLoggingIn = loggingInWith !== null;

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    // The server can be briefly unreachable (while it restarts after an update). Ask again a
    // few times so the other sign-in buttons are not missing for the whole visit.
    const ask = (attempt: number) => {
      fetchExtraSignIns().then((available) => {
        if (cancelled) {
          return;
        }
        if (available) {
          setExtraSignIns(available);
        } else if (attempt < 6) {
          timer = setTimeout(() => ask(attempt + 1), 3000);
        }
      });
    };
    ask(1);
    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, []);

  const handleLogin = useCallback(
    async (provider: Provider) => {
      if (isLoggingIn) {
        return;
      }

      setLoggingInWith(provider);

      try {
        const result: AuthResult = await SIGN_INS[provider].login();

        if (result.type === "success") {
          await setAccessToken(result.accessToken);
          setMusicService(SIGN_INS[provider].service);
          // A new account must not play with the previous account's Apple Music.
          resetAppleMusicPlayer();
          // Nor should the home-screen widget keep showing the previous account's words.
          void clearWordWidget();
          void clearCardsWidget();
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
        setLoggingInWith(null);
      }
    },
    [isLoggingIn],
  );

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
        {(["google", "apple"] as const)
          .filter((provider) => extraSignIns[provider])
          .map((provider, index) => {
            // The first sign-in on offer is the recommended one: green, with a tag.
            const recommended = index === 0;
            return (
              <View key={provider} className={index > 0 ? "mt-3" : ""}>
                {recommended ? (
                  <Text className="mb-2 text-[11px] font-bold uppercase tracking-widest text-[#1DB954]">
                    Recommended
                  </Text>
                ) : null}
                <Pressable
                  className={`flex-row items-center justify-center py-4 active:opacity-90 disabled:opacity-60 ${
                    recommended ? "bg-[#1DB954]" : "bg-white"
                  }`}
                  disabled={isLoggingIn}
                  onPress={() => handleLogin(provider)}
                  accessibilityRole="button"
                  accessibilityLabel={
                    recommended ? `${SIGN_INS[provider].label}, recommended` : SIGN_INS[provider].label
                  }
                >
                  {loggingInWith === provider ? (
                    <ActivityIndicator color="#000000" />
                  ) : (
                    <>
                      <Text className="mr-3 text-[18px] font-bold text-black">
                        {SIGN_INS[provider].label}
                      </Text>
                      <FontAwesome5 name={SIGN_INS[provider].icon} size={20} color="#000000" />
                    </>
                  )}
                </Pressable>
              </View>
            );
          })}
        {/* Spotify only lets a handful of invited testers in for now, so it is shown as coming
            soon. Holding the button still signs a tester in. */}
        <Pressable
          className="mt-3 flex-row items-center justify-center border border-[#333333] py-4 active:opacity-80"
          disabled={isLoggingIn}
          onPress={() =>
            Alert.alert(
              "Spotify is coming soon",
              "Spotify sign-in isn't open to everyone yet. Use YouTube Music or Apple Music for now.",
            )
          }
          onLongPress={() => handleLogin("spotify")}
          delayLongPress={1500}
          accessibilityRole="button"
          accessibilityLabel="Continue with Spotify, coming soon"
        >
          {loggingInWith === "spotify" ? (
            <ActivityIndicator color="#888888" />
          ) : (
            <>
              <FontAwesome5 name="spotify" size={18} color="#666666" />
              <Text className="ml-3 text-[16px] font-bold text-[#888888]">Spotify</Text>
              <Text className="ml-3 border border-[#444444] px-2 py-0.5 text-[10px] font-bold uppercase tracking-widest text-[#888888]">
                Coming soon
              </Text>
            </>
          )}
        </Pressable>
        <Text className="mt-3 text-center text-[12px] leading-4 text-[#777777]">
          Mimic reads your playlists to find songs to learn from. It is not affiliated
          with Spotify, YouTube or Apple.
        </Text>
      </View>

      <StatusBar style="light" />
    </View>
  );
}
