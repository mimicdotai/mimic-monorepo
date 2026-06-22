import * as SecureStore from "expo-secure-store";

const SELECTED_PLAYLIST_KEY = "selected_playlist_id";

export async function getSelectedPlaylistId(): Promise<string | null> {
  return SecureStore.getItemAsync(SELECTED_PLAYLIST_KEY);
}

export async function setSelectedPlaylistId(id: string): Promise<void> {
  await SecureStore.setItemAsync(SELECTED_PLAYLIST_KEY, id);
}

export function languageCodeToLabel(code: string): string {
  return code.toUpperCase();
}
