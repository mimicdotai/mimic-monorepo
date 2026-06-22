import { API_BASE_URL } from "../config";

export type TrackImageOptions = {
  size?: number;
  redirect?: boolean;
};

export function getTrackImageUrl(
  spotifyTrackId: string,
  options: TrackImageOptions = {},
): string {
  const params = new URLSearchParams();

  if (options.redirect) {
    params.set("redirect", "true");
  }

  if (options.size !== undefined) {
    params.set("size", String(options.size));
  }

  const query = params.toString();
  const encodedId = encodeURIComponent(spotifyTrackId);
  console.log("getTrackImageUrl", `${API_BASE_URL}/tracks/${encodedId}/image${query ? `?${query}` : ""}`);

  return `${API_BASE_URL}/tracks/${encodedId}/image${query ? `?${query}` : ""}`;
}
