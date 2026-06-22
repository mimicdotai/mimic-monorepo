import { makeRedirectUri } from "expo-auth-session";
import { Platform } from "react-native";

const defaultHost = Platform.select({
  android: "10.0.2.2",
  default: "127.0.0.1",
});

function normalizeApiBaseUrl(value: string | undefined): string {
  const trimmed = value?.trim().replace(/^["']|["']$/g, "");
  if (trimmed) {
    return trimmed.replace(/\/+$/, "");
  }
  return `http://${defaultHost}:8000`;
}

/** Base URL for Mimic API requests from the app. */
export const API_BASE_URL = normalizeApiBaseUrl(process.env.EXPO_PUBLIC_API_URL);

/** Deep link the backend redirects to after Spotify OAuth. */
export const APP_AUTH_REDIRECT_URI = makeRedirectUri({
  scheme: "acme",
  path: "auth/callback",
});
