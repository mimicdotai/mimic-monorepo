import * as WebBrowser from "expo-web-browser";

import { API_BASE_URL, APP_AUTH_REDIRECT_URI } from "../config";

export type SpotifyAuthResult =
  | { type: "success"; accessToken: string }
  | { type: "cancel" }
  | { type: "error"; message: string };

type TokenResponse = {
  access_token: string;
  token_type?: string;
};

export async function loginWithSpotify(): Promise<SpotifyAuthResult> {
  const loginUrl = new URL(`${API_BASE_URL}/auth/spotify/login`);
  console.log("redirect_uri", APP_AUTH_REDIRECT_URI);
  loginUrl.searchParams.set("redirect_uri", APP_AUTH_REDIRECT_URI);
  loginUrl.searchParams.set("client", "mobile");
  //force login
  loginUrl.searchParams.set("consent", "true");

  const result = await WebBrowser.openAuthSessionAsync(
    loginUrl.toString(),
    APP_AUTH_REDIRECT_URI,
  );

  if (result.type === "cancel" || result.type === "dismiss") {
    return { type: "cancel" };
  }

  if (result.type !== "success") {
    return { type: "error", message: "Spotify login failed." };
  }

  const callbackUrl = new URL(result.url);
  const error = callbackUrl.searchParams.get("error");

  if (error) {
    return {
      type: "error",
      message: callbackUrl.searchParams.get("error_description") ?? error,
    };
  }

  const exchangeCode = callbackUrl.searchParams.get("code");

  if (!exchangeCode) {
    return { type: "error", message: "Missing exchange code from auth callback." };
  }

  const tokenResponse = await fetch(`${API_BASE_URL}/auth/exchange`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code: exchangeCode }),
  });

  if (!tokenResponse.ok) {
    return {
      type: "error",
      message: "Failed to exchange authorization code for access token.",
    };
  }

  const data = (await tokenResponse.json()) as TokenResponse;

  if (!data.access_token) {
    return { type: "error", message: "Backend did not return an access token." };
  }

  return { type: "success", accessToken: data.access_token };
}
