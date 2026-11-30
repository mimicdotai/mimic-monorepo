import { apiFetch } from "./client";

// Artwork addresses are public Spotify CDN links, so they can be kept for the session.
const resolvedUrls = new Map<string, string>();
const inFlight = new Map<string, Promise<string>>();

/**
 * Public address of a track's album artwork.
 *
 * The app asks the API for the address (with the user's login) and then loads the
 * picture straight from Spotify's CDN, because image requests on Android do not
 * reliably carry the Authorization header.
 */
export function fetchTrackImageUrl(
  spotifyTrackId: string,
  size?: number,
): Promise<string> {
  const key = `${spotifyTrackId}:${size ?? "default"}`;

  const known = resolvedUrls.get(key);
  if (known) {
    return Promise.resolve(known);
  }
  const running = inFlight.get(key);
  if (running) {
    return running;
  }

  const query = size !== undefined ? `?size=${size}` : "";
  const request = apiFetch<{ url: string }>(
    `/tracks/${encodeURIComponent(spotifyTrackId)}/image-url${query}`,
  )
    .then((response) => {
      resolvedUrls.set(key, response.url);
      return response.url;
    })
    .finally(() => {
      inFlight.delete(key);
    });
  inFlight.set(key, request);
  return request;
}
