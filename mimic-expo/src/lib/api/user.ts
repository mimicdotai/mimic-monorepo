import { apiFetch } from "./client";

export type User = {
  id: string;
  spotify_id: string;
  display_name: string | null;
  email: string | null;
  spotify_uri: string | null;
  country: string | null;
  product: string | null;
  preferred_language: string | null;
};

export function fetchCurrentUser(): Promise<User> {
  return apiFetch<User>("/auth/me");
}
