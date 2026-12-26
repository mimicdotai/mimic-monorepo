import { type MusicService, setMusicService } from "../music/service";
import { apiFetch } from "./client";

export type User = {
  id: string;
  spotify_id: string | null;
  music_service?: MusicService;
  display_name: string | null;
  email: string | null;
  spotify_uri: string | null;
  country: string | null;
  product: string | null;
  preferred_language: string | null;
  /** When the account was made. Missing on older servers. */
  created_at?: string | null;
};

/** Accounts younger than this are shown the tutorials. */
const NEW_ACCOUNT_DAYS = 30;
let accountCreatedAt: string | null = null;

/**
 * Whether the signed-in account is a new one. False when that is not known, so a tutorial is
 * never shown to someone who has used the app for months.
 */
export function isNewAccount(): boolean {
  if (!accountCreatedAt) {
    return false;
  }
  const made = Date.parse(accountCreatedAt);
  return Number.isFinite(made) && Date.now() - made < NEW_ACCOUNT_DAYS * 24 * 3600 * 1000;
}

export async function fetchCurrentUser(): Promise<User> {
  const user = await apiFetch<User>("/auth/me");
  // Remembered app-wide: it decides which playback controls and wording are shown.
  setMusicService(user.music_service);
  accountCreatedAt = user.created_at ?? null;
  return user;
}
