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

// The playlist covers shown on the welcome screen, one per language that has its own art.
const COVERS: { language: string; image: number }[] = [
  { language: "Japanese", image: require("../../assets/covers/ja.jpg") },
  { language: "Spanish", image: require("../../assets/covers/es.jpg") },
  { language: "Korean", image: require("../../assets/covers/ko.jpg") },
  { language: "French", image: require("../../assets/covers/fr.jpg") },
  { language: "German", image: require("../../assets/covers/de.jpg") },
  { language: "Italian", image: require("../../assets/covers/it.jpg") },
  { language: "Norwegian", image: require("../../assets/covers/no.jpg") },
  { language: "Ukrainian", image: require("../../assets/covers/uk.jpg") },
  { language: "Russian", image: require("../../assets/covers/ru.jpg") },
];

// Builds for invited Spotify testers set EXPO_PUBLIC_SPOTIFY_LOGIN=1: the Spotify button then
// signs in on a tap. In every other build it reads "coming soon" (a long press still works).
const SPOTIFY_LOGIN_OPEN = process.env.EXPO_PUBLIC_SPOTIFY_LOGIN === "1";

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
          <Text className="text-[#1DB954]">songs you already love</Text>
        </Text>

        {/* The playlist cover of each language. */}
        <ScrollView
          horizontal
          className="-mx-6 mt-6"
          contentContainerClassName="px-6"
          showsHorizontalScrollIndicator={false}
        >
          {COVERS.map((cover) => (
            <View key={cover.language} className="mr-3">
              <Image
                source={cover.image}
                className="h-[150px] w-[150px]"
                accessibilityLabel={`${cover.language} playlist cover`}
              />
              <Text className="mt-2 text-[12px] font-bold uppercase tracking-widest text-[#888888]">
                {cover.language}
              </Text>
            </View>
          ))}
        </ScrollView>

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
            // Both sign-ins look the same: neither service is put ahead of the other.
            return (
              <View key={provider} className={index > 0 ? "mt-3" : ""}>
                <Pressable
                  className="flex-row items-center justify-center bg-white py-4 active:opacity-90 disabled:opacity-60"
                  disabled={isLoggingIn}
                  onPress={() => handleLogin(provider)}
                  accessibilityRole="button"
                  accessibilityLabel={SIGN_INS[provider].label}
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
            SPOTIFY_LOGIN_OPEN
              ? handleLogin("spotify")
              : Alert.alert(
                  "Spotify is coming soon",
                  "Spotify sign-in isn't open to everyone yet. Use YouTube Music or Apple Music for now.",
                )
          }
          onLongPress={() => handleLogin("spotify")}
          delayLongPress={1500}
          accessibilityRole="button"
          accessibilityLabel={
            SPOTIFY_LOGIN_OPEN ? "Continue with Spotify" : "Continue with Spotify, coming soon"
          }
        >
          {loggingInWith === "spotify" ? (
            <ActivityIndicator color="#888888" />
          ) : (
            <>
              <FontAwesome5
                name="spotify"
                size={18}
                color={SPOTIFY_LOGIN_OPEN ? "#1DB954" : "#666666"}
              />
              <Text
                className={`ml-3 text-[16px] font-bold ${
                  SPOTIFY_LOGIN_OPEN ? "text-white" : "text-[#888888]"
                }`}
              >
                {SPOTIFY_LOGIN_OPEN ? "Continue with Spotify" : "Spotify"}
              </Text>
              {SPOTIFY_LOGIN_OPEN ? null : (
                <Text className="ml-3 border border-[#444444] px-2 py-0.5 text-[10px] font-bold uppercase tracking-widest text-[#888888]">
                  Coming soon
                </Text>
              )}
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
