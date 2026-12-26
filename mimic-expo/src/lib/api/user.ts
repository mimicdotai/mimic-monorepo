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

export async function fetchCurrentUser(): Promise<User> {
  const user = await apiFetch<User>("/auth/me");
  // Remembered app-wide: it decides which playback controls and wording are shown.
  setMusicService(user.music_service);
  return user;
}
