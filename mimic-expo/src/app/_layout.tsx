import "../global.css";

import { Stack } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { AppleMusicPlayerHost } from "../components/appleMusic/AppleMusicPlayerHost";
import { YouTubePlayerHost } from "../components/youtube/YouTubePlayerHost";

WebBrowser.maybeCompleteAuthSession();

export default function Layout() {
  return (
    <SafeAreaProvider>
      <Stack screenOptions={{ headerShown: false }}>
        {/* "/" is the home tabs; signing in lives at its own address so the two never collide. */}
        <Stack.Screen name="login" />
        <Stack.Screen name="auth/callback" options={{ animation: "none" }} />
        <Stack.Screen name="language" />
        <Stack.Screen name="starter-playlist" />
        <Stack.Screen name="generate-playlist" />
        <Stack.Screen name="find-songs" />
        <Stack.Screen name="rewards" />
        <Stack.Screen name="analytics" />
        <Stack.Screen name="games/index" />
        <Stack.Screen name="games/speed" />
        <Stack.Screen name="games/listen" />
        <Stack.Screen name="games/fill" />
        <Stack.Screen name="settings/languages" />
        <Stack.Screen name="settings/flashcards" />
        <Stack.Screen name="settings/feedback" />
        <Stack.Screen name="tutorial" />
        <Stack.Screen name="settings/delete-account" />
        <Stack.Screen name="(home)" />
        <Stack.Screen name="dictionary/word" />
        <Stack.Screen name="track/[spotifyTrackId]" />
        <Stack.Screen name="track/lyrics/[spotifyTrackId]" />
        <Stack.Screen name="track/card/edit" />
        <Stack.Screen name="review/daily" />
        <Stack.Screen name="review/practice" />
        <Stack.Screen name="review/session" />
      </Stack>
      {/* Above every screen, so a line keeps playing while moving around the app. */}
      <YouTubePlayerHost />
      <AppleMusicPlayerHost />
    </SafeAreaProvider>
  );
}
