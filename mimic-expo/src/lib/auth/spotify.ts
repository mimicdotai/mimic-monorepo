import * as WebBrowser from "expo-web-browser";

import { API_BASE_URL, APP_AUTH_REDIRECT_URI } from "../config";

export type AuthResult =
  | { type: "success"; accessToken: string }
  | { type: "cancel" }
  | { type: "error"; message: string };

/** Kept for existing imports. */
export type SpotifyAuthResult = AuthResult;

type TokenResponse = {
  access_token: string;
  token_type?: string;
};

/**
 * Open a sign-in page of the backend in the browser and wait for it to hand back a one-time
 * code, which is then traded for the app's access token.
 */
async function signInThroughBackend(loginUrl: URL, serviceName: string): Promise<AuthResult> {
  loginUrl.searchParams.set("redirect_uri", APP_AUTH_REDIRECT_URI);

  const result = await WebBrowser.openAuthSessionAsync(
    loginUrl.toString(),
    APP_AUTH_REDIRECT_URI,
  );

  if (result.type === "cancel" || result.type === "dismiss") {
    return { type: "cancel" };
  }

  if (result.type !== "success") {
    return { type: "error", message: `${serviceName} login failed.` };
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

export function loginWithSpotify(): Promise<AuthResult> {
  const loginUrl = new URL(`${API_BASE_URL}/auth/spotify/login`);
  loginUrl.searchParams.set("client", "mobile");
  // Always show Spotify's consent screen so a different account can be chosen.
  loginUrl.searchParams.set("consent", "true");
  return signInThroughBackend(loginUrl, "Spotify");
}

/** Sign in with Apple, followed by the "Connect Apple Music" page. */
export function loginWithApple(): Promise<AuthResult> {
  return signInThroughBackend(new URL(`${API_BASE_URL}/auth/apple/login`), "Apple");
}

/** Whether the server has Apple sign-in set up; the Apple button is hidden until it does. */
export async function isAppleSignInAvailable(): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE_URL}/auth/providers`);
    if (!response.ok) {
      return false;
    }
    const data = (await response.json()) as { apple?: boolean };
    return data.apple === true;
  } catch {
    return false;
  }
}
